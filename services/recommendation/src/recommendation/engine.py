"""Tính điểm bằng NumPy từ artifact của `recsys.history.train` (cùng công thức với `model.score`)."""

import json
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from recommendation.settings import get_settings

# Hàng mới mượn vector và độ phổ biến của ngần này món giống nhất (PRODUCT_RESEARCH_4 mục 5.4)
BORROW_FROM = 20
SAME_LEAF_BONUS = 0.05
SIMILAR = 50


@dataclass(frozen=True)
class NewItem:
    """Sản phẩm thêm sau lúc train: chỉ có nội dung."""

    product_id: str
    category_path: list[str]
    text: np.ndarray


def _codes(names: list[str], known: np.ndarray) -> np.ndarray:
    """Mã danh mục; danh mục chưa có lúc train được mã mới."""
    codes = {name: i for i, name in enumerate(known.tolist())}
    return np.array([codes.setdefault(name, len(codes)) for name in names], dtype=np.int64)


@dataclass
class Engine:
    ids: list[str]
    version: str
    arrays: dict[str, np.ndarray]

    @classmethod
    def load(cls, directory: Path) -> "Engine":
        with np.load(directory / "model.npz", allow_pickle=False) as saved:
            arrays = {k: saved[k] for k in saved.files}
        ids = json.loads((directory / "items.json").read_text())
        if len(ids) != len(arrays["item_vectors"]):
            raise ValueError("items.json và model.npz không cùng một lần train")
        if "text" not in arrays:
            raise ValueError("model.npz bản cũ, thiếu vector nội dung: chạy lại make train-recommendation")
        return cls(ids, json.loads((directory / "metadata.json").read_text())["model_version"], arrays)

    def __post_init__(self):
        # Độ dài vector trước khi chuẩn hóa, xem `similar`; món có trong mô hình là 1
        self.arrays.setdefault("cohesion", np.ones(len(self.ids), np.float32))
        self.index = {product_id: i for i, product_id in enumerate(self.ids)}
        self._trending = np.argsort(-self.arrays["trending"], kind="stable")

    def with_new_items(self, items: list[NewItem]) -> "Engine":
        """Thêm hàng mới mà không train lại: vector và độ phổ biến lấy trung bình của các món giống nhất."""
        items = [i for i in items if i.product_id not in self.index]
        if not items:
            return self
        a = self.arrays
        text = np.stack([i.text for i in items]).astype(np.float32)
        leaf = _codes([" > ".join(i.category_path) for i in items], a["leaf_names"])
        branch = _codes([" > ".join(i.category_path[:2]) for i in items], a["branch_names"])
        near = np.concatenate([
            np.argpartition(-(text[rows] @ a["text"].T + SAME_LEAF_BONUS * (leaf[rows, None] == a["leaf"][None])),
                            BORROW_FROM - 1, axis=1)[:, :BORROW_FROM]
            for rows in np.array_split(np.arange(len(items)), len(items) // 500 + 1)])
        vectors = a["item_vectors"][near].mean(1)
        cohesion = np.linalg.norm(vectors, axis=1)
        vectors /= np.maximum(cohesion[:, None], 1e-9)
        # `popularity` = trọng số × log(1 + số lượt): lấy trung bình trên số lượt, không trên log
        weight = float(a["popularity_weight"])
        popularity = weight * np.log1p(np.expm1(a["popularity"][near] / weight).mean(1))
        nothing = np.full((len(items), a["complement"].shape[1]), -1, a["complement"].dtype)
        extra = {"text": text, "leaf": leaf, "branch": branch, "item_vectors": vectors, "cohesion": cohesion,
                 "popularity": popularity, "trending": np.zeros(len(items)), "complement": nothing, "complement_score": np.zeros(nothing.shape)}
        return replace(self, ids=self.ids + [i.product_id for i in items],
                       arrays={**a, **{k: np.concatenate([a[k], v.astype(a[k].dtype)]) for k, v in extra.items()}})

    def with_buyers(self, buyers: dict[str, int], prior: float) -> "Engine":
        """Hàng thịnh hành = số người mua trên sàn + `prior` người mua giả định chia theo tỉ lệ của Amazon.

        Sàn còn ít đơn thì gần như theo Amazon; đơn nhiều dần thì số thật lấn át.
        """
        trending = self.arrays["trending"]
        trending = trending * (prior / max(float(trending.sum()), 1.0))
        for product_id, count in buyers.items():
            if product_id in self.index:
                trending[self.index[product_id]] += count
        return replace(self, arrays={**self.arrays, "trending": trending})

    def known(self, product_ids: list[str]) -> list[int]:
        return [self.index[p] for p in product_ids if p in self.index]

    def trending(self) -> np.ndarray:
        return self._trending

    def for_history(self, history: list[int], k: int) -> tuple[np.ndarray, np.ndarray]:
        """(sản phẩm, điểm) giảm dần. `history`: gần nhất trước, ít nhất một phần tử."""
        a = self.arrays
        recent = history[:len(a["recency"])]
        weight = np.exp(a["recency"][:len(recent)])
        pooled = (weight / weight.sum()) @ a["item_vectors"][recent]
        user = pooled + np.maximum(pooled @ a["w1"].T + a["b1"], 0) @ a["w2"].T + a["b2"]
        user /= max(np.linalg.norm(user), 1e-9)
        score = a["item_vectors"] @ user + a["popularity"]
        k = min(k, len(score) - 1)
        top = np.argpartition(-score, k)[:k]
        top = top[np.argsort(-score[top], kind="stable")]
        return top, score[top]

    def related(self, item: int, history: list[int]) -> int | None:
        """Sản phẩm trong lịch sử cùng nhánh danh mục và giống `item` nhất, để viết lý do."""
        branch = self.arrays["branch"]
        same = [h for h in history if branch[h] == branch[item]]
        if not same:
            return None
        return same[int(np.argmax(self.arrays["item_vectors"][same] @ self.arrays["item_vectors"][item]))]

    def similar(self, item: int) -> np.ndarray:
        """Hàng thay thế, cùng nhánh danh mục, giống nhất trước.

        Vector trung bình nằm gần tâm nên gần mọi món hơn thực tế. Nhân lại `cohesion` thì được đúng
        độ giống trung bình của các món cho mượn; không nhân thì hàng mới chiếm chỗ gần gấp ba phần của nó.
        """
        a = self.arrays
        same = np.flatnonzero(a["branch"] == a["branch"][item])  # lọc trước: nhanh gấp mấy lần tính cả catalog
        same = same[same != item]
        learned = (a["item_vectors"][same] @ a["item_vectors"][item]) * a["cohesion"][same] * a["cohesion"][item]
        likeness = (a["text"][same] @ a["text"][item] + 0.5 * learned
                    + SAME_LEAF_BONUS * (a["leaf"][same] == a["leaf"][item]))
        return same[np.argsort(-likeness, kind="stable")[:SIMILAR]]

    def complements(self, items: list[int]) -> list[tuple[int, float, int]]:
        """(sản phẩm, điểm, món trong giỏ kéo nó vào), cộng điểm khi nhiều món cùng kéo."""
        total: dict[int, float] = {}
        source: dict[int, tuple[float, int]] = {}
        for item in items:
            for other, score in zip(self.arrays["complement"][item], self.arrays["complement_score"][item]):
                if other < 0 or other in items:
                    continue
                total[int(other)] = total.get(int(other), 0.0) + float(score)
                source[int(other)] = max(source.get(int(other), (0.0, item)), (float(score), item))
        return [(i, s, source[i][1]) for i, s in sorted(total.items(), key=lambda x: -x[1])]


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return Engine.load(Path(get_settings().model_dir))


@lru_cache(maxsize=1)
def model_items() -> frozenset[str]:
    """Sản phẩm có sẵn trong mô hình; worker chỉ cần danh sách này, không nạp cả mô hình."""
    return frozenset(json.loads((Path(get_settings().model_dir) / "items.json").read_text()))
