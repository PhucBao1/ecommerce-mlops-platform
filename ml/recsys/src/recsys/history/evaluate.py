"""Recall@20, NDCG@20, độ phủ, độ mới (EVAL_PLAN)."""

from typing import Callable

import numpy as np

from recsys.history.data import EvalSet

K = 20


def top_k(scores: np.ndarray, seen: list[np.ndarray], k: int = K) -> np.ndarray:
    scores = scores.astype(np.float32, copy=True)
    rows = np.repeat(np.arange(len(seen)), [len(s) for s in seen])
    scores[rows, np.concatenate(seen)] = -np.inf
    top = np.argpartition(-scores, k, axis=1)[:, :k]
    order = np.argsort(-np.take_along_axis(scores, top, 1), axis=1, kind="stable")
    return np.take_along_axis(top, order, 1)


def evaluate(score: Callable[[np.ndarray], np.ndarray], data: EvalSet, popularity: np.ndarray, *,
             batch: int = 1024) -> dict:
    """`popularity`: số tương tác lúc train, để đo độ mới (−log2 xác suất gặp sản phẩm)."""
    recall, ndcg, shown = [], [], []
    discount = 1 / np.log2(np.arange(2, K + 2))
    for i in range(0, len(data.truth), batch):
        top = top_k(score(data.history[i:i + batch]), data.seen[i:i + batch])
        shown.append(top)
        for items, truth in zip(top, data.truth[i:i + batch]):
            hit = np.isin(items, truth)
            recall.append(hit.sum() / min(len(truth), K))
            ndcg.append((hit * discount).sum() / discount[:min(len(truth), K)].sum())
    shown = np.concatenate(shown)
    share = (popularity + 1) / (popularity.sum() + len(popularity))
    return {"recall": np.array(recall), "ndcg": np.array(ndcg),
            "coverage": len(np.unique(shown)) / len(popularity), "novelty": float(-np.log2(share[shown]).mean())}


def summary(r: dict) -> dict[str, float]:
    return {"recall_at_20": float(r["recall"].mean()), "ndcg_at_20": float(r["ndcg"].mean()),
            "coverage_at_20": r["coverage"], "novelty": r["novelty"]}


def lift(model: np.ndarray, baseline: np.ndarray, *, samples: int = 1000, seed: int = 7) -> dict[str, float]:
    """Mức hơn tương đối của trung bình, khoảng tin cậy 95% bằng bootstrap theo người dùng."""
    rng = np.random.default_rng(seed)
    n = len(model)
    draws = [model[i].mean() / max(baseline[i].mean(), 1e-9) - 1 for i in (rng.integers(0, n, n) for _ in range(samples))]
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"lift": float(model.mean() / max(baseline.mean(), 1e-9) - 1), "low": float(low), "high": float(high)}
