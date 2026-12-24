"""Baseline và bảng đồng xuất hiện (slot `cart.complements`)."""

import numpy as np
import scipy.sparse as sp

from recsys.history.data import Interactions


def trending(x: Interactions, until: int, days: int, n_items: int) -> np.ndarray:
    recent = x.item[(x.day < until) & (x.day >= until - days) & x.positive]
    return np.bincount(recent, minlength=n_items).astype(np.float32)


def cooccurrence(x: Interactions, n_items: int, *, max_items: int = 50) -> sp.csr_matrix:
    """Số người có cả hai sản phẩm. Người có quá nhiều sản phẩm bị bỏ: gần như ghép ngẫu nhiên."""
    counts = np.bincount(x.user)
    keep = (counts[x.user] >= 2) & (counts[x.user] <= max_items)
    users = np.unique(x.user[keep], return_inverse=True)[1]
    m = sp.csr_matrix((np.ones(keep.sum(), np.float32), (users, x.item[keep])), shape=(users.max() + 1, n_items))
    pairs = (m.T @ m).tocsr()
    pairs.setdiag(0)
    pairs.eliminate_zeros()
    return pairs


def item_similarity(pairs: sp.csr_matrix, count: np.ndarray, *, shrink: float = 20) -> sp.csr_matrix:
    """Cosine có co về 0: cặp chỉ gặp một hai lần không được điểm cao."""
    out = pairs.tocoo()
    norm = np.sqrt(count[out.row] * count[out.col])
    out.data = (out.data / (norm + shrink)).astype(np.float32)
    return out.tocsr()


def knn_scores(similarity: sp.csr_matrix, history: np.ndarray) -> np.ndarray:
    row, col = np.nonzero(history >= 0)
    h = sp.csr_matrix((np.ones(len(row), np.float32), (row, history[row, col])),
                      shape=(len(history), similarity.shape[0]))
    return (h @ similarity).toarray()
