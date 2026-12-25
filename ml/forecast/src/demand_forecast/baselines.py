"""Baseline: seasonal naive chu kỳ 7, Croston, TSB, và mốc tham chiếu "luôn bằng 0".

Mỗi hàm nhận `units[:, :cut]` (đã cắt) và trả (sản phẩm, 14, 3) theo p10/p50/p90.
"""

import numpy as np
from scipy.stats import nbinom, norm, poisson

from demand_forecast import HORIZON, QUANTILES
from demand_forecast.data import YEAR

ALPHA = 0.1  # hệ số làm trơn quen dùng cho hàng bán thưa


def seasonal_scale(history: np.ndarray, first: np.ndarray, power: int) -> np.ndarray:
    """Trung bình |y_t − y_{t−7}|^power trong 364 ngày cuối, chỉ tính khi sản phẩm đã có mặt."""
    cut = history.shape[1]
    recent = history[:, max(0, cut - YEAR - 7):].astype(np.float32)
    error = np.abs(recent[:, 7:] - recent[:, :-7]) ** power
    day = np.arange(cut - error.shape[1], cut)
    known = day[None, :] - 7 >= first[:, None]
    return (error * known).sum(1) / np.maximum(known.sum(1), 1)


def seasonal_naive(history: np.ndarray, first: np.ndarray) -> np.ndarray:
    """p50 = cùng thứ tuần trước; khoảng theo độ lệch của sai số mùa vụ, rộng dần theo số tuần."""
    step = np.arange(HORIZON)
    point = history[:, history.shape[1] - 7 + step % 7].astype(np.float32)
    sigma = np.sqrt(seasonal_scale(history, first, 2))[:, None] * np.sqrt(1 + step // 7)
    out = np.stack([point + norm.ppf(q) * sigma for q in QUANTILES], axis=2)
    return np.maximum(out, 0).astype(np.float32)


def dispersion(history: np.ndarray, first: np.ndarray, window: int = 182) -> np.ndarray:
    """Phương sai / trung bình của nửa năm gần nhất (≥ 1, 1 = Poisson)."""
    cut = history.shape[1]
    recent = history[:, max(0, cut - window):].astype(np.float32)
    n = np.clip(cut - first, 1, recent.shape[1])
    mean = recent.sum(1) / n
    var = (recent**2).sum(1) / n - mean**2
    return np.maximum(var / np.maximum(mean, 1e-9), 1.0)


def count_quantiles(mean: np.ndarray, phi: np.ndarray) -> np.ndarray:
    """Phân vị của biến đếm có trung bình `mean`, phương sai `phi`·mean (nhị thức âm / Poisson)."""
    mean = np.maximum(mean, 1e-6).astype(np.float64)
    phi = np.broadcast_to(phi.reshape(-1, *[1] * (mean.ndim - 1)), mean.shape)
    wide = phi > 1.01
    safe = np.where(wide, phi, 2.0)
    return np.stack([
        np.where(wide, nbinom.ppf(q, mean / (safe - 1), 1 / safe), poisson.ppf(q, mean))
        for q in QUANTILES
    ], axis=-1).astype(np.float32)


def _flat(rate: np.ndarray, history: np.ndarray, first: np.ndarray) -> np.ndarray:
    quantiles = count_quantiles(rate, dispersion(history, first))
    return np.repeat(quantiles[:, None, :], HORIZON, axis=1)


def croston(history: np.ndarray, first: np.ndarray) -> np.ndarray:
    """Croston có sửa lệch Syntetos-Boylan: làm trơn cỡ đơn và khoảng cách giữa hai ngày có bán."""
    size, gap, since = _start(history, first)
    for t in range(max(0, history.shape[1] - YEAR), history.shape[1]):
        y = history[:, t].astype(np.float64)
        sold, live = y > 0, t >= first
        size = np.where(sold, size + ALPHA * (y - size), size)
        gap = np.where(sold, gap + ALPHA * (since - gap), gap)
        since = np.where(sold, 1, since + live)
    return _flat((1 - ALPHA / 2) * size / gap, history, first)


def tsb(history: np.ndarray, first: np.ndarray) -> np.ndarray:
    """TSB: làm trơn xác suất có bán **mỗi ngày**, nên hàng ngừng bán tụt dần về 0."""
    size, gap, _ = _start(history, first)
    chance = 1 / gap
    for t in range(max(0, history.shape[1] - YEAR), history.shape[1]):
        y = history[:, t].astype(np.float64)
        sold, live = y > 0, t >= first
        size = np.where(sold, size + ALPHA * (y - size), size)
        chance = np.where(live, chance + ALPHA * (sold - chance), chance)
    return _flat(size * chance, history, first)


def _start(history: np.ndarray, first: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Giá trị đầu: cỡ đơn và khoảng cách trung bình trong 364 ngày cuối."""
    cut = history.shape[1]
    recent = history[:, max(0, cut - YEAR):]
    sales = (recent > 0).sum(1)
    size = recent.sum(1) / np.maximum(sales, 1)
    gap = np.maximum(np.clip(cut - first, 1, recent.shape[1]) / np.maximum(sales, 1), 1.0)
    return size.astype(np.float64), gap, np.ones(len(size))


def zero(history: np.ndarray, first: np.ndarray) -> np.ndarray:
    return np.zeros((len(history), HORIZON, len(QUANTILES)), np.float32)
