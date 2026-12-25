"""Chronos-2 zero-shot trên CPU (model card: https://huggingface.co/amazon/chronos-2, Apache-2.0).

Không truyền covariate: dữ liệu Amazon không có lịch sử giá hay khuyến mãi.
"""

import numpy as np

from demand_forecast import HORIZON, QUANTILES
from demand_forecast.data import Demand

MODEL = "amazon/chronos-2"
REVISION = "915ec4364a8c2ad819c5cbfaf17fb092943969b0"
# Ngày lịch sử đưa vào (model nhận tới 8.192). Đo trên điểm cắt chỉnh tham số: 512 và 1.024 ngày
# chỉ giảm WQL dưới 1% mà lâu gấp 2–3 lần trên CPU
CONTEXT = 256


def load_pipeline(threads: int = 6):
    import torch
    from chronos import Chronos2Pipeline

    torch.set_num_threads(threads)
    return Chronos2Pipeline.from_pretrained(MODEL, revision=REVISION, device_map="cpu")


def predict(pipeline, demand: Demand, cut: int, rows: np.ndarray | None = None, *,
            context: int = CONTEXT, batch: int = 32) -> np.ndarray:
    """Dự báo cho `rows` (mặc định: mọi sản phẩm đủ lịch sử); hàng khác để 0."""
    out = np.zeros((len(demand.units), HORIZON, len(QUANTILES)), np.float32)
    rows = np.flatnonzero(demand.eligible(cut)) if rows is None else rows
    # Gom chuỗi dài gần bằng nhau vào một lô cho đỡ phần đệm
    length = np.minimum(demand.age(cut), min(context, cut))[rows]
    rows = rows[np.argsort(length, kind="stable")]
    for lo in range(0, len(rows), batch):
        part = rows[lo:lo + batch]
        begin = np.maximum(demand.first[part], max(0, cut - context))
        series = [demand.units[r, b:cut].astype(np.float32) for r, b in zip(part, begin)]
        quantiles, _ = pipeline.predict_quantiles(
            series, prediction_length=HORIZON, quantile_levels=list(QUANTILES), batch_size=batch)
        out[part] = np.stack([np.asarray(q)[0] for q in quantiles])
    return np.sort(np.maximum(out, 0), axis=2)
