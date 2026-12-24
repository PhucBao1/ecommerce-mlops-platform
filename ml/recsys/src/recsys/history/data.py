"""Dữ liệu cho two-tower theo lịch sử (design doc recsys-v2 4.3).

`Interactions` giữ mọi tương tác dạng mảng, sắp theo (người dùng, thời gian). Chia theo **thời gian**:
model chỉ thấy những gì xảy ra trước mốc cắt, phần sau mốc dùng để chấm.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq

HISTORY = 20  # số sản phẩm gần nhất đưa vào tháp người dùng


@dataclass
class Items:
    ids: list[str]
    titles: list[str]
    leaf: np.ndarray    # danh mục sâu nhất, đã mã hóa
    branch: np.ndarray  # hai cấp danh mục đầu
    text: np.ndarray    # embedding nội dung, chuẩn hóa
    leaf_names: np.ndarray    # tên theo mã, để service xếp danh mục cho hàng thêm sau
    branch_names: np.ndarray

    @property
    def n(self) -> int:
        return len(self.ids)


def passage(row: dict) -> str:
    """Giống hệt `ecom_common.embedding.product_passage`, nơi tính vector cho hàng mới."""
    return ". ".join([row["title"], " ".join(row["category_path"]), *row["features"][:3]])


def load_items(catalog: Path, embed, cache: Path) -> Items:
    """`embed(list[str]) -> ndarray`. Embedding tính một lần rồi giữ ở `cache`."""
    rows = pq.read_table(catalog).sort_by("selected_rank").to_pylist()
    ids = [f"prd_{r['parent_asin'].lower()}" for r in rows]
    key = json.dumps(ids)
    if cache.exists() and (saved := np.load(cache, allow_pickle=False))["key"] == key:
        text = saved["text"]
    else:
        text = np.concatenate([embed([passage(r) for r in rows[i:i + 64]]) for i in range(0, len(rows), 64)])
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache, key=key, text=text.astype(np.float32))

    def codes(depth):
        return np.unique([" > ".join(r["category_path"][:depth]) for r in rows], return_inverse=True)

    (leaf_names, leaf), (branch_names, branch) = codes(None), codes(2)
    return Items(ids, [r["title"] for r in rows], leaf, branch, text.astype(np.float32), leaf_names, branch_names)


@dataclass
class Interactions:
    user: np.ndarray    # int32, tăng dần
    item: np.ndarray    # chỉ số trong Items
    day: np.ndarray     # số ngày từ 1970
    positive: np.ndarray  # rating >= 4

    def where(self, mask: np.ndarray) -> "Interactions":
        return Interactions(self.user[mask], self.item[mask], self.day[mask], self.positive[mask])

    def before(self, day: int) -> "Interactions":
        return self.where(self.day < day)

    def positives(self) -> "Interactions":
        return self.where(self.positive)


def load_interactions(path: Path, items: Items) -> Interactions:
    table = ds.dataset(path, format="parquet").to_table(columns=["user_id", "product_id", "rating", "ts"])
    item = pc.index_in(table["product_id"], pa.array(items.ids)).combine_chunks()
    user = pc.dictionary_encode(table["user_id"].combine_chunks()).indices.to_numpy()
    seconds = pc.cast(table["ts"], pa.timestamp("us"), safe=False).cast(pa.int64()).to_numpy() // 1_000_000
    order = np.lexsort((seconds, user))
    return Interactions(user[order].astype(np.int32), item.to_numpy(zero_copy_only=False)[order].astype(np.int32),
                        (seconds[order] // 86400).astype(np.int32),
                        table["rating"].to_numpy()[order] >= 4)


def day_of(date: str) -> int:
    return int(np.datetime64(date, "D").astype(int))


def next_item_pairs(x: Interactions) -> tuple[np.ndarray, np.ndarray]:
    """(vị trí của sản phẩm đích, số sản phẩm trước đó của cùng người, tối đa HISTORY)."""
    first = np.r_[True, x.user[1:] != x.user[:-1]]
    start = np.maximum.accumulate(np.where(first, np.arange(len(first)), 0))
    seen = np.arange(len(first)) - start
    target = np.flatnonzero(seen > 0)
    return target, np.minimum(seen[target], HISTORY)


def history_window(item: np.ndarray, end: np.ndarray, length: np.ndarray) -> np.ndarray:
    """Ma trận [len(end), HISTORY]: cột 0 là sản phẩm gần nhất, -1 là chỗ trống."""
    back = np.arange(1, HISTORY + 1)
    index = end[:, None] - back
    return np.where(back <= length[:, None], item[np.maximum(index, 0)], -1)


def trend_by_period(x: Interactions, cut: int, periods: int, n_items: int, *, days: int = 30) -> tuple[np.ndarray, np.ndarray]:
    """(kỳ của từng tương tác, log độ phổ biến theo kỳ). Kỳ 0 là `days` ngày ngay trước `cut`.

    Mẫu ở kỳ p dùng độ phổ biến của kỳ p+1 (đã qua), nên không lộ chính sản phẩm phải đoán.
    """
    period = (cut - 1 - x.day) // days
    keep = (period <= periods) & x.positive
    counts = np.zeros((periods + 1, n_items), np.float32)
    np.add.at(counts, (period[keep], x.item[keep]), 1)
    return period, np.log1p(counts)


@dataclass
class EvalSet:
    history: np.ndarray       # [n, HISTORY]
    seen: list[np.ndarray]    # mọi sản phẩm đã tương tác, không gợi ý lại
    truth: list[np.ndarray]


def eval_set(x: Interactions, start: int, end: int, *, users: int, seed: int = 7) -> EvalSet:
    """Người có ít nhất một sản phẩm thích trước `start` và thích sản phẩm mới trong [start, end)."""
    past, future = x.before(start), x.where((x.day >= start) & (x.day < end) & x.positive)
    liked = past.positives()
    candidates = np.intersect1d(liked.user, future.user)
    chosen = np.sort(np.random.default_rng(seed).permutation(candidates)[:users])

    def span(y, u):
        return np.searchsorted(y.user, u, "left"), np.searchsorted(y.user, u, "right")

    a, b = span(liked, chosen)
    history = history_window(liked.item, b, np.minimum(b - a, HISTORY))
    pa_, pb = span(past, chosen)
    fa, fb = span(future, chosen)
    return EvalSet(history, [past.item[i:j] for i, j in zip(pa_, pb)],
                   [np.unique(future.item[i:j]) for i, j in zip(fa, fb)])
