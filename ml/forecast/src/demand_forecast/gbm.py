"""LightGBM toàn catalog: một model cho mọi sản phẩm, dự báo trực tiếp từng ngày trong 14 ngày.

Hai biến thể: `quantile` (ba model, mỗi phân vị một) và `tweedie` (một model cho trung bình, rồi
suy phân vị bằng nhị thức âm với độ phân tán của từng sản phẩm).
Mẫu học lấy từ các gốc cũ hơn `cut` ít nhất 14 ngày, nên đích của chúng luôn nằm trước điểm cắt.
"""

import lightgbm as lgb
import numpy as np

from demand_forecast import HORIZON, QUANTILES
from demand_forecast.baselines import count_quantiles, dispersion
from demand_forecast.data import MIN_HISTORY, YEAR, Demand

WINDOWS = (7, 14, 28, 56, 91, 182, 364)
ORIGINS = 26  # 26 gốc cách nhau 14 ngày = một năm
ROWS_PER_ORIGIN = 46_000
ROUNDS = 300
PARAMS = {
    "learning_rate": 0.05, "num_leaves": 63, "min_data_in_leaf": 200, "feature_fraction": 0.8,
    "bagging_fraction": 0.8, "bagging_freq": 1, "max_bin": 127, "seed": 7, "verbose": -1,
    "deterministic": True, "force_row_wise": True,
}


def features(demand: Demand, cut: int, rows: np.ndarray, step: np.ndarray) -> np.ndarray:
    """Đặc trưng cho từng cặp (sản phẩm, ngày thứ `step` sau điểm cắt); chỉ đọc trước `cut`."""
    past = demand.units[:, max(0, cut - YEAR):cut].astype(np.float32)
    age = demand.age(cut)
    base = [past[:, -w:].sum(1) / np.clip(age, 1, w) for w in WINDOWS]
    base.append((past > 0).mean(1))
    base.append((past[:, -28:] > 0).mean(1))
    sold = past[:, ::-1] > 0
    base.append(np.where(sold.any(1), sold.argmax(1), YEAR))  # số ngày từ lần bán cuối
    base.append(past[:, -91:].std(1))
    base.append(np.minimum(age, 3 * YEAR))
    out = [column[rows] for column in base]

    # Cùng thứ trong 1, 4, 8 tuần gần nhất
    weekday = np.stack([past[:, past.shape[1] - 7 * w:][:, : 7].astype(np.float32) for w in range(1, 9)])
    slot = step % 7
    for weeks in (1, 4, 8):
        out.append(weekday[:weeks].mean(0)[rows, slot])

    # Cùng kỳ năm trước: 7 ngày quanh ngày đích, và mức cả catalog so với 28 ngày trước đó
    last_year = np.cumsum(np.pad(past, ((0, 0), (1, 0))), axis=1)
    middle = step  # cột 0 của `past` là đúng 364 ngày trước điểm cắt
    low, high = np.maximum(middle - 3, 0), middle + 4
    out.append((last_year[rows, high] - last_year[rows, low]) / (high - low))
    total = demand.units[:, max(0, cut - YEAR - 28):cut].sum(0).astype(np.float64)
    season = [total[28 + max(s - 3, 0):28 + s + 4].mean() / max(total[:28].mean(), 1e-9) for s in range(HORIZON)]
    out.append(np.array(season)[step])

    weekday_of = np.array([demand.day(cut + s).weekday() for s in range(HORIZON)])
    out.append(weekday_of[step])
    out.append(step)
    return np.column_stack(out).astype(np.float32)


def training_set(demand: Demand, cut: int, seed: int = 7, per_origin: int = ROWS_PER_ORIGIN):
    """Mỗi gốc lấy nửa mẫu từ hàng bán đều, nửa từ bán thưa (nếu không, bán đều chỉ còn 12%)."""
    rng = np.random.default_rng(seed)
    blocks, targets = [], []
    for k in range(1, ORIGINS + 1):
        origin = cut - HORIZON * k
        if origin < YEAR + 28:
            break
        eligible, regular = demand.eligible(origin), demand.regular(origin)
        for group in (regular, ~regular):
            pool = np.flatnonzero(eligible & group)
            if not len(pool):
                continue
            pick = rng.choice(len(pool) * HORIZON, min(per_origin // 2, len(pool) * HORIZON), replace=False)
            rows, step = pool[pick // HORIZON], pick % HORIZON
            blocks.append(features(demand, origin, rows, step))
            targets.append(demand.units[rows, origin + step].astype(np.float32))
    if not blocks:
        raise ValueError(f"Cần ít nhất {YEAR + 28 + HORIZON} ngày trước điểm cắt để train")
    return np.concatenate(blocks), np.concatenate(targets)


def fit_predict(demand: Demand, cut: int, kind: str, *, threads: int = 6, rounds: int = ROUNDS,
                per_origin: int = ROWS_PER_ORIGIN) -> np.ndarray:
    x, y = training_set(demand, cut, per_origin=per_origin)
    data = lgb.Dataset(x, y, params=PARAMS, free_raw_data=True)
    if kind == "quantile":
        objectives = [{"objective": "quantile", "alpha": q} for q in QUANTILES]
    elif kind == "tweedie":
        objectives = [{"objective": "tweedie", "tweedie_variance_power": 1.2}]
    else:
        raise ValueError(kind)
    models = [lgb.train({**PARAMS, **o, "num_threads": threads}, data, rounds) for o in objectives]
    del x, y, data

    n = len(demand.units)
    out = np.empty((n, HORIZON, len(models)), np.float32)
    for lo in range(0, n, 5000):
        rows = np.arange(lo, min(lo + 5000, n))
        grid = features(demand, cut, np.repeat(rows, HORIZON), np.tile(np.arange(HORIZON), len(rows)))
        for m, model in enumerate(models):
            out[rows, :, m] = model.predict(grid, num_threads=threads).reshape(len(rows), HORIZON)
    if kind == "tweedie":
        history = demand.units[:, :cut]
        return count_quantiles(out[:, :, 0], dispersion(history, demand.first))
    return np.sort(np.maximum(out, 0), axis=2)


__all__ = ["MIN_HISTORY", "features", "fit_predict", "training_set"]
