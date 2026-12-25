import numpy as np
import pytest

from demand_forecast.data import START, Demand


@pytest.fixture
def demand() -> Demand:
    """60 sản phẩm, 700 ngày: 20 bán đều có nhịp tuần, 39 bán thưa, 1 mới lên 10 ngày cuối."""
    rng = np.random.default_rng(0)
    days = 700
    week = 1 + 0.8 * np.sin(2 * np.pi * np.arange(days) / 7)
    rate = np.concatenate([rng.uniform(2, 10, 20), rng.uniform(0.02, 0.5, 40)])
    units = rng.poisson(rate[:, None] * week).astype(np.int16)
    first = np.zeros(60, np.int64)
    first[59] = days - 10
    units[59, :days - 10] = 0
    return Demand(np.array([f"P{i:03d}" for i in range(60)]), units, first, START)


class FakePipeline:
    """Thay Chronos-2 trong test: phân vị của 28 ngày cuối, không tải model."""

    def predict_quantiles(self, series, prediction_length, quantile_levels, batch_size):
        assert all(s.dtype == np.float32 and len(s) >= 30 for s in series)
        out = [np.tile(np.quantile(s[-28:], quantile_levels), (1, prediction_length, 1)) for s in series]
        return out, None


@pytest.fixture
def pipeline() -> FakePipeline:
    return FakePipeline()
