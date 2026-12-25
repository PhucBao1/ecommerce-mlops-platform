"""WQL, MASE, tỉ lệ đáp ứng đủ hàng; khoảng tin cậy 95% bằng bootstrap theo sản phẩm.

Bootstrap bốc lại **sản phẩm** (mọi điểm cắt của một sản phẩm đi cùng nhau) vì các ngày của cùng
một sản phẩm không độc lập. Nó không đo được dao động giữa các thời kỳ, nên báo thêm số điểm cắt
thắng seasonal naive.
"""

import numpy as np

from demand_forecast import QUANTILES

REPLICATES = 1000
EQUAL_STOCK = 1.5  # tổng hàng / tổng nhu cầu khi so tỉ lệ đáp ứng giữa các model


def pinball(actual: np.ndarray, forecast: np.ndarray) -> np.ndarray:
    """2 × pinball, cộng qua 14 ngày: (sản phẩm, 14), (sản phẩm, 14, 3) → (sản phẩm, 3)."""
    error = actual[:, :, None] - forecast
    q = np.array(QUANTILES)
    return 2 * np.maximum(q * error, (q - 1) * error).sum(1)


def stock_levels(forecast: np.ndarray) -> dict[str, np.ndarray]:
    """Lượng hàng cho cả 14 ngày suy từ phân vị ngày.

    sum_p90: cộng p90 từng ngày (coi các ngày cùng xấu một lúc).
    pooled:  tổng p50 + căn tổng bình phương (p90 − p50) (coi các ngày độc lập).
    """
    p50, p90 = forecast[:, :, 1], forecast[:, :, 2]
    return {
        "sum_p90": np.ceil(p90.sum(1)),
        "pooled": np.ceil(p50.sum(1) + np.sqrt(((p90 - p50) ** 2).sum(1))),
    }


def per_product(actual: np.ndarray, forecast: np.ndarray, scale: np.ndarray) -> dict[str, np.ndarray]:
    """Các tổng cộng dồn được cho từng (sản phẩm, điểm cắt); tỉ số tính sau khi gộp."""
    loss = pinball(actual, forecast)
    demand = actual.sum(1)
    scaled = scale > 0  # MASE không xác định khi chuỗi học không đổi
    mae = np.abs(actual - forecast[:, :, 1]).mean(1)
    out = {
        "loss": loss.mean(1), "loss_p10": loss[:, 0], "loss_p50": loss[:, 1], "loss_p90": loss[:, 2],
        "demand": demand, "n": np.ones(len(demand)),
        "mase": np.where(scaled, mae / np.where(scaled, scale, 1), 0), "mase_n": scaled,
        "covered_p90": (actual <= forecast[:, :, 2]).mean(1),
    }
    for name, stock in stock_levels(forecast).items():
        out[f"{name}_filled"] = np.minimum(demand, stock)
        out[f"{name}_stock"] = stock
        out[f"{name}_met"] = demand <= stock
    # Dự báo càng cao thì đáp ứng càng nhiều, nên phải so ở cùng tổng lượng hàng: co giãn để mọi
    # model cùng ôm 1,5 lần nhu cầu, chỉ còn khác nhau ở chỗ chia hàng cho sản phẩm nào.
    # (Hệ số co giãn lấy từ nhu cầu thật nên đây là thước so sánh, không phải chính sách nhập.)
    total = forecast[:, :, 2].sum(1)
    equal = total * EQUAL_STOCK * demand.sum() / max(total.sum(), 1e-9)
    out["equal_filled"] = np.minimum(demand, equal)
    return {k: np.asarray(v, np.float64) for k, v in out.items()}


RATIOS = {
    "wql": ("loss", "demand"),
    "wql_p10": ("loss_p10", "demand"),
    "wql_p50": ("loss_p50", "demand"),
    "wql_p90": ("loss_p90", "demand"),
    "mase": ("mase", "mase_n"),
    "coverage_p90": ("covered_p90", "n"),
    "fill_rate_equal_stock": ("equal_filled", "demand"),
    # fill_rate = phần nhu cầu có hàng để bán; full_rate = tỉ lệ lần nhập không thiếu cái nào
    **{f"{m}_{s}": (f"{s}_{c}", d) for s in ("sum_p90", "pooled")
       for m, c, d in (("fill_rate", "filled", "demand"), ("full_rate", "met", "n"), ("stock_ratio", "stock", "demand"))},
}


def ratios(sums: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    with np.errstate(divide="ignore", invalid="ignore"):
        return {name: sums[a] / sums[b] for name, (a, b) in RATIOS.items()}


def summarise(parts: dict[str, dict[str, np.ndarray]], product: np.ndarray, origin: np.ndarray,
              reference: str, *, replicates: int = REPLICATES, seed: int = 7) -> dict:
    """`parts[model]` là đầu ra `per_product` nối qua các điểm cắt, cùng thứ tự hàng ở mọi model."""
    _, code = np.unique(product, return_inverse=True)
    n = code.max() + 1
    rng = np.random.default_rng(seed)
    summed = {m: {k: np.bincount(code, v, n) for k, v in p.items()} for m, p in parts.items()}
    boot = {m: {k: np.empty(replicates) for k in p} for m, p in parts.items()}
    for b in range(replicates):  # cùng một lần bốc cho mọi model → so theo cặp
        weight = np.bincount(rng.integers(0, n, n), minlength=n).astype(np.float64)
        for m, sums in summed.items():
            for k, v in sums.items():
                boot[m][k][b] = weight @ v
    draws = {m: ratios(s) for m, s in boot.items()}

    def interval(x):
        return [round(float(v), 4) for v in np.nanpercentile(x, (2.5, 97.5))]

    origins = np.unique(origin)
    by_origin = {m: np.array([p["loss"][origin == o].sum() / p["demand"][origin == o].sum() for o in origins])
                 for m, p in parts.items()}
    out = {}
    for m, sums in summed.items():
        point = ratios({k: v.sum() for k, v in sums.items()})
        out[m] = {name: {"value": round(float(v), 4), "ci95": interval(draws[m][name])} for name, v in point.items()}
        for metric in ("wql", "mase"):
            base = ratios({k: v.sum() for k, v in summed[reference].items()})[metric]
            ci = interval(draws[m][metric] / draws[reference][metric])
            out[m][f"{metric}_vs_{reference}"] = {"value": round(float(point[metric] / base), 4), "ci95": ci}
        out[m]["wql_by_origin"] = [round(float(v), 4) for v in by_origin[m]]
        out[m]["origins_won"] = int((by_origin[m] < by_origin[reference]).sum())
        # Thắng = cả khoảng tin cậy của tỉ số WQL nằm dưới 1
        out[m]["beats_reference"] = bool(m != reference and out[m][f"wql_vs_{reference}"]["ci95"][1] < 1)
    return out
