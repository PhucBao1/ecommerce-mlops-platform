"""Tính điểm bằng NumPy từ artifact của `recsys.history.train` (cùng công thức với `model.score`)."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from recommendation.settings import get_settings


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
        return cls(ids, json.loads((directory / "metadata.json").read_text())["model_version"], arrays)

    def __post_init__(self):
        self.index = {product_id: i for i, product_id in enumerate(self.ids)}
        self._trending = np.argsort(-self.arrays["trending"], kind="stable")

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
        row = self.arrays["similar"][item]
        return row[row >= 0]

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
