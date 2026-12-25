"""Dự báo nhu cầu 14 ngày theo sản phẩm (US-3.5, docs/design/demand-forecast.md).

Nhu cầu ở đây là số review/ngày của Amazon, tín hiệu thay cho lượng bán, không phải đơn thật.
"""

HORIZON = 14
QUANTILES = (0.1, 0.5, 0.9)
