"""Train two-tower theo lịch sử, so với baseline, xuất artifact cho service `recommendation`.

    python -m recsys.history.train --out data/models/recommendation

1. Chọn cấu hình trên **validation** (07–12/2022), model chỉ thấy dữ liệu trước 07/2022.
2. Train lại với dữ liệu trước 2023, chấm **một lần** trên test (01–09/2023).
Model chỉ được đưa vào A/B khi Recall@20 trên test hơn baseline ≥ 2% (US-1.5 AC3).
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from recsys.history import baselines as base
from recsys.history.data import (
    HISTORY,
    Interactions,
    Items,
    day_of,
    eval_set,
    history_window,
    load_interactions,
    load_items,
    next_item_pairs,
    trend_by_period,
)
from recsys.history.embed import embedder
from recsys.history.evaluate import evaluate, lift, summary
from recsys.history.model import HistoryTwoTower, score

VALID, TEST, END = day_of("2022-07-01"), day_of("2023-01-01"), day_of("2024-01-01")
WINDOWS = (30, 90, 365)
AB_THRESHOLD = 0.02
NEIGHBOURS = 50
PERIODS = 24  # chỉ học đích trong 24 kỳ 30 ngày gần nhất; lịch sử của mẫu thì không giới hạn


def fit(items: Items, x: Interactions, cut: int, *, steps: int, batch: int, lr: float, seed: int = 7, log=print) -> dict:
    """Train trên dữ liệu trước `cut`, trả các mảng để chấm điểm."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    x = x.before(cut).positives()
    period, trend = trend_by_period(x, cut, PERIODS, items.n)
    target, length = next_item_pairs(x)
    recent = period[target] < PERIODS
    target, length = target[recent], length[recent]
    trend_t = torch.from_numpy(trend)
    model = HistoryTwoTower(items)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, lr, total_steps=steps, pct_start=0.1)
    started, total = time.time(), 0.0
    model.train()
    for step in range(1, steps + 1):
        pick = rng.integers(0, len(target), batch)
        history = history_window(x.item, target[pick], length[pick])
        # Softmax trên cả 20.000 sản phẩm: không phải sửa lệch do lấy mẫu âm
        logits = model(torch.from_numpy(history), trend_t[torch.from_numpy(period[target[pick]] + 1).long()])
        loss = F.cross_entropy(logits, torch.from_numpy(x.item[target[pick]]).long())
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        schedule.step()
        total += loss.item()
        if step % 250 == 0:
            log(f"  bước {step}/{steps} loss {total / 250:.4f} ({time.time() - started:.0f}s, {len(target):,} cặp)")
            total = 0.0
    log(f"  trọng số độ phổ biến {model.trend_weight.item():.2f}, scale {model.scale.exp().item():.1f}")
    return model.export(trend[0])


class Scorers:
    """Các cách chấm điểm, cùng dữ liệu trước `cut`."""

    def __init__(self, items: Items, x: Interactions, cut: int, arrays: dict):
        self.arrays, self.n = arrays, items.n
        past = x.before(cut)
        self.count = np.bincount(past.item, minlength=items.n).astype(np.float32)
        self.trending = {d: base.trending(x, cut, d, items.n) for d in WINDOWS}
        liked = past.positives()
        self.pairs = base.cooccurrence(liked, items.n)
        self.similarity = base.item_similarity(self.pairs, np.bincount(liked.item, minlength=items.n).astype(np.float32))

    def trend(self, days):
        return lambda h: np.broadcast_to(self.trending[days], (len(h), self.n))

    def knn(self, h):
        # Người không có láng giềng nào thì xếp theo độ phổ biến
        return base.knn_scores(self.similarity, h) + 1e-6 * self.trending[365] / self.trending[365].max()

    def tower(self, h):
        return score(self.arrays, h)


def neighbours(matrix_row_scores, allowed: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    s = np.where(allowed, matrix_row_scores, -np.inf)
    top = np.argpartition(-s, k, axis=1)[:, :k]
    order = np.argsort(-np.take_along_axis(s, top, 1), axis=1)
    top = np.take_along_axis(top, order, 1)
    value = np.take_along_axis(s, top, 1)
    return np.where(np.isfinite(value) & (value > 0), top, -1).astype(np.int32), np.nan_to_num(value, neginf=0).astype(np.float32)


def item_tables(items: Items, scorers: Scorers, *, min_pairs: int = 5) -> dict[str, np.ndarray]:
    """`similar`: hàng thay thế, cùng nhánh danh mục. `complement`: hay được mua cùng, khác danh mục lá."""
    vectors, out = scorers.arrays["item_vectors"], {"similar": [], "complement": [], "complement_score": []}
    pairs = scorers.pairs.multiply(scorers.pairs >= min_pairs).tocsr()
    strong = base.item_similarity(pairs, scorers.count, shrink=20)
    for i in range(0, items.n, 1000):
        rows = np.arange(i, min(i + 1000, items.n))
        same_branch = items.branch[rows, None] == items.branch[None]
        likeness = items.text[rows] @ items.text.T + 0.5 * (vectors[rows] @ vectors.T)
        likeness[np.arange(len(rows)), rows] = -np.inf
        likeness += 0.05 * (items.leaf[rows, None] == items.leaf[None])
        out["similar"].append(neighbours(likeness, same_branch, NEIGHBOURS)[0])
        ids, value = neighbours(strong[rows].toarray(), items.leaf[rows, None] != items.leaf[None], NEIGHBOURS)
        out["complement"].append(ids)
        out["complement_score"].append(value)
    return {k: np.concatenate(v) for k, v in out.items()}


def choose_on_validation(items: Items, x: Interactions, args) -> int:
    """In kết quả validation, trả cửa sổ thịnh hành tốt nhất (baseline mạnh nhất)."""
    arrays = fit(items, x, VALID, steps=args.steps, batch=args.batch, lr=args.lr)
    scorers = Scorers(items, x, VALID, arrays)
    data = eval_set(x, VALID, TEST, users=args.eval_users)
    valid = {f"trending_{d}d": evaluate(scorers.trend(d), data, scorers.count) for d in WINDOWS}
    valid["item_knn"] = evaluate(scorers.knn, data, scorers.count)
    valid["two_tower"] = evaluate(scorers.tower, data, scorers.count)
    print(f"Validation, {len(data.truth):,} người")
    for name, r in valid.items():
        print(f"  {name:22}", {k: round(v, 4) for k, v in summary(r).items()})
    days = max(WINDOWS, key=lambda d: valid[f"trending_{d}d"]["recall"].mean())
    print(f"Baseline tốt nhất: trending {days} ngày;", lift(valid["two_tower"]["recall"], valid[f"trending_{days}d"]["recall"]))
    return days


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", type=Path, default="data/dev/catalog_subset.parquet")
    parser.add_argument("--interactions", type=Path, default="data/dev/gold/fct_user_item_interactions")
    parser.add_argument("--embedding-model", type=Path, default="data/models/multilingual-e5-small")
    parser.add_argument("--out", type=Path, default="data/models/recommendation")
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--batch", type=int, default=1024)
    parser.add_argument("--lr", type=float, default=3e-3)
    parser.add_argument("--eval-users", type=int, default=30_000)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--valid-only", action="store_true", help="chỉ thử cấu hình, không đụng tới test")
    parser.add_argument("--trending-days", type=int, choices=WINDOWS, help="cửa sổ đã chọn ở lần --valid-only trước; bỏ qua validation")
    parser.add_argument("--mlflow", default="data/dev/mlruns")
    args = parser.parse_args()
    torch.set_num_threads(args.threads)

    items = load_items(args.catalog, embedder(args.embedding_model), args.out / "_cache/text.npz")
    x = load_interactions(args.interactions, items)
    print(f"{items.n:,} sản phẩm, {len(x.user):,} tương tác")

    days = args.trending_days or choose_on_validation(items, x, args)
    if args.valid_only:
        return

    # ---- train lại, chấm test một lần
    arrays = fit(items, x, TEST, steps=args.steps, batch=args.batch, lr=args.lr)
    scorers = Scorers(items, x, TEST, arrays)
    data = eval_set(x, TEST, END, users=args.eval_users)
    test = {**{f"trending_{d}d": evaluate(scorers.trend(d), data, scorers.count) for d in WINDOWS},
            "item_knn": evaluate(scorers.knn, data, scorers.count),
            "two_tower": evaluate(scorers.tower, data, scorers.count)}
    report = {name: summary(r) for name, r in test.items()}
    comparisons = {f"two_tower_vs_{b}": lift(test["two_tower"]["recall"], test[b]["recall"]) for b in test if b != "two_tower"}
    tables = item_tables(items, scorers)
    coverage = float(((tables["complement"] >= 0).sum(1) >= 3).mean())
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    metadata = {
        "model_version": f"history-two-tower-{version}", "history": HISTORY, "trending_days": days,
        "steps": args.steps, "batch": args.batch, "lr": args.lr, "train_until": "2023-01-01", "test_users": len(data.truth),
        "test": report, "comparisons": comparisons, "complement_coverage": coverage,
        "ab_eligible": all(c["lift"] >= AB_THRESHOLD for c in comparisons.values()),
    }
    print(json.dumps(metadata, indent=2, ensure_ascii=False))

    args.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out / "model.npz", **scorers.arrays, **tables, trending=scorers.trending[days],
                        leaf=items.leaf, branch=items.branch)
    (args.out / "items.json").write_text(json.dumps(items.ids))
    (args.out / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")

    import mlflow

    mlflow.set_tracking_uri(Path(args.mlflow).resolve().as_uri())
    mlflow.set_experiment("recommendation")
    with mlflow.start_run(run_name=metadata["model_version"]):
        mlflow.log_params({k: metadata[k] for k in ("steps", "batch", "lr", "trending_days", "train_until")})
        mlflow.log_metrics({f"test_{n}_{k}": v for n, r in report.items() for k, v in r.items()})
        mlflow.log_metrics({f"{n}_{k}": v for n, r in comparisons.items() for k, v in r.items()})
        mlflow.log_artifact(str(args.out / "metadata.json"))


if __name__ == "__main__":
    main()
