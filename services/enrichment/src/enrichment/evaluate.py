"""Bộ chấm tự động (US-3.3 AC1, design doc mục 5): giấu `details`, trích lại từ tiêu đề và mô tả, so với `details` gốc.

    python -m enrichment.evaluate --meta data/dev/_work/meta --exclude data/dev/catalog_subset.parquet \\
        --split holdout --per-branch 600 --out data/dev/enrichment

Sản phẩm chấm lấy ngoài tập đang bán. `tune` để chỉnh prompt và khung; `holdout` chỉ chạy khi đã chốt, và chỉ lần chạy
đó mới ghi `precision.json` quyết định thuộc tính nào được tự ghi. Kết quả từng sản phẩm lưu lại nên chạy lại
không tốn tiền lần nữa.
"""

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from enrichment.extract import BudgetExceeded, Found, LLMUnavailable, extract, fingerprint, product_text, supported
from enrichment.settings import get_settings
from enrichment.taxonomy import branch_of, load_taxonomy


def split_of(asin: str) -> str:
    return "tune" if int(hashlib.sha256(asin.encode()).hexdigest(), 16) % 10 < 3 else "holdout"


def sample(meta: Path, exclude: Path, split: str, per_branch: int) -> list[dict]:
    """Sản phẩm có từ 3 thuộc tính chuẩn hóa được; thứ tự theo mã băm nên lần nào cũng ra cùng mẫu."""
    import pyarrow.parquet as pq

    seen = set(pq.read_table(exclude, columns=["parent_asin"])["parent_asin"].to_pylist())
    pool = defaultdict(list)
    columns = ["parent_asin", "title", "features", "description", "category_path", "details"]
    for path in sorted(meta.glob("*.parquet")):
        for row in pq.read_table(path, columns=columns).to_pylist():
            branch = branch_of(row["category_path"])
            if branch is None or row["parent_asin"] in seen or split_of(row["parent_asin"]) != split:
                continue
            seen.add(row["parent_asin"])
            details = {k: str(v) for k, v in json.loads(row["details"]).items()}
            gold = {a.id: a.normalize(raw) for a in branch.attributes.values() if (raw := a.find(details))}
            gold = {k: v for k, v in gold.items() if v}
            if len(gold) >= 3:
                text = product_text(row["title"], row["features"], row["description"] or "")
                pool[branch.id].append({"asin": row["parent_asin"], "branch": branch.id, "text": text, "gold": gold})
    order = lambda r: hashlib.sha256(f"sample:{r['asin']}".encode()).hexdigest()  # noqa: E731
    return [r for rows in pool.values() for r in sorted(rows, key=order)[:per_branch]]


def predict(row: dict) -> dict | None:
    branch = load_taxonomy()[row["branch"]]
    try:
        result = extract(list(branch.attributes.values()), row["text"])
    except LLMUnavailable as exc:
        print("bỏ qua", row["asin"], exc)
        return None
    return {"asin": row["asin"], "branch": row["branch"], "gold": row["gold"], "dropped": result.dropped,
            "cost": result.cost_usd, "model": result.model,
            "found": [vars(f) for f in result.found]}


def recheck(row: dict, text: str) -> dict:
    """Áp luật bằng chứng hiện tại lên kết quả đã lưu: siết luật thì chấm lại được mà không gọi LLM."""
    attributes = load_taxonomy()[row["branch"]].attributes
    kept = [f for f in row["found"] if supported(attributes[f["attribute"]], f["value"], f["evidence"], text)]
    return {**row, "found": kept, "dropped": row["dropped"] + len(row["found"]) - len(kept)}


def wilson(k: int, n: int) -> tuple[float, float]:
    """Khoảng tin cậy 95% của tỉ lệ k/n."""
    if not n:
        return 0.0, 1.0
    z, p = 1.96, k / n
    center, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (center - half) / (1 + z * z / n), (center + half) / (1 + z * z / n)


def score(rows: list[dict]) -> dict[str, dict]:
    """Chỉ chấm giá trị mà `details` cũng có; `details` thiếu thì không biết đúng sai."""
    total: dict[tuple, Counter] = defaultdict(Counter)
    for row in rows:
        branch = load_taxonomy()[row["branch"]]
        found = {f["attribute"]: Found(**f) for f in row["found"]}
        for name, gold in row["gold"].items():
            count = total[row["branch"], name]
            count["gold"] += 1
            if name in found:
                count["scored"] += 1
                count["correct"] += branch.attributes[name].same(found[name].value, gold)
    out: dict[str, dict] = defaultdict(dict)
    for (branch_id, name), c in sorted(total.items()):
        low, high = wilson(c["correct"], c["scored"])
        out[branch_id][name] = {
            "gold": c["gold"], "scored": c["scored"], "correct": c["correct"],
            "precision": round(c["correct"] / c["scored"], 4) if c["scored"] else None,
            "ci95": [round(low, 4), round(high, 4)], "recall": round(c["correct"] / c["gold"], 4)}
    return out


def report(rows: list[dict]) -> str:
    lines = ["| Nhánh | Thuộc tính | Precision | KTC 95% | Recall | Đã chấm |", "|---|---|---|---|---|---|"]
    for branch, attributes in score(rows).items():
        for name, m in attributes.items():
            precision = "—" if m["precision"] is None else f"{m['precision']:.3f}"
            lines.append(f"| {branch} | {name} | {precision} | {m['ci95'][0]:.2f}–{m['ci95'][1]:.2f} | "
                         f"{m['recall']:.3f} | {m['scored']} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--meta", type=Path, required=True)
    parser.add_argument("--exclude", type=Path, required=True)
    parser.add_argument("--split", choices=["tune", "holdout"], default="tune")
    parser.add_argument("--per-branch", type=int, default=100)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--precision-file", type=Path, help="ghi kết quả holdout để service dùng")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    log = args.out / f"{args.split}-{fingerprint()}.jsonl"
    done = {r["asin"]: r for r in map(json.loads, log.read_text().splitlines())} if log.exists() else {}
    wanted = sample(args.meta, args.exclude, args.split, args.per_branch)
    todo = [r for r in wanted if r["asin"] not in done]
    print(f"{len(wanted)} sản phẩm, còn {len(todo)} chưa chạy")
    with log.open("a") as f, ThreadPoolExecutor(get_settings().llm_concurrency) as pool:
        try:
            for row in pool.map(predict, todo):
                if row:
                    done[row["asin"]] = row
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except BudgetExceeded:
            print("Khóa hết ngân sách, dừng; chạy lại để tiếp tục")
            pool.shutdown(cancel_futures=True)
    rows = [recheck(done[r["asin"]], r["text"]) for r in wanted if r["asin"] in done]
    print(report(rows))
    cost = sum(r["cost"] for r in rows)
    kept, dropped = sum(len(r["found"]) for r in rows), sum(r["dropped"] for r in rows)
    print(f"\n{len(rows)} sản phẩm, {cost:.4f} USD ({1000 * cost / max(len(rows), 1):.3f} USD/1.000), "
          f"bỏ {dropped}/{kept + dropped} giá trị vì bằng chứng không đạt")
    if args.precision_file:
        if args.split != "holdout" or len(rows) < len(wanted):
            parser.error("chỉ ghi số đo khi đã chạy hết tập holdout")
        body = {"fingerprint": fingerprint(), "models": sorted({r["model"] for r in rows}), "products": len(rows),
                "branches": score(rows)}
        args.precision_file.write_text(json.dumps(body, indent=2) + "\n")


if __name__ == "__main__":
    main()
