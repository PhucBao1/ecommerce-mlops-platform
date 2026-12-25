import numpy as np
import pytest

from demand_forecast import HORIZON, baselines, gbm
from demand_forecast.backtest import MODELS, ORIGINS, SPACING, choose, cutoffs, forecast
from demand_forecast.data import Demand


@pytest.fixture(autouse=True)
def small_gbm(monkeypatch):
    full = gbm.fit_predict
    monkeypatch.setattr(gbm, "fit_predict", lambda d, c, k, threads=1: full(d, c, k, threads=1, rounds=15, per_origin=600))


def test_backtest_has_eight_origins_of_fourteen_days():
    """US-3.5 AC3: 8 điểm cắt; điểm chỉnh tham số kết thúc trước điểm báo cáo đầu tiên."""
    cuts = cutoffs(1520)
    assert len(cuts) == ORIGINS == 8
    assert cuts[-1] + HORIZON == 1520
    assert set(np.diff(cuts)) == {SPACING} and SPACING >= HORIZON
    assert max(cutoffs(1520, "tuning")) + HORIZON <= cuts[0]


@pytest.mark.parametrize("model", MODELS)
def test_forecast_ignores_everything_after_the_cutoff(model, demand, pipeline):
    """US-3.5 AC3: đổi toàn bộ tương lai, dự báo không đổi một số nào."""
    cut = 640
    changed = Demand(demand.product_ids, demand.units.copy(), demand.first)
    changed.units[:, cut:] = 999
    a = forecast(model, demand, cut, threads=1, pipeline=pipeline)
    b = forecast(model, changed, cut, threads=1, pipeline=pipeline)
    np.testing.assert_array_equal(a, b)
    assert a.shape == (60, HORIZON, 3)
    assert (a >= 0).all() and (np.diff(a, axis=2) >= 0).all()


def test_training_targets_end_before_the_cutoff(demand):
    """US-3.5 AC3: đích của LightGBM nằm trước điểm cắt, kể cả khi quên cắt mảng."""
    cut = 640
    changed = Demand(demand.product_ids, demand.units.copy(), demand.first)
    changed.units[:, cut:] = 999
    for a, b in zip(gbm.training_set(demand, cut, per_origin=600), gbm.training_set(changed, cut, per_origin=600)):
        np.testing.assert_array_equal(a, b)


def test_weekday_and_last_year_features_point_at_the_right_day():
    units = np.tile(np.arange(700) % 7, (1, 1)).astype(np.int16)
    demand = Demand(np.array(["A"]), units, np.array([0]))
    step = np.arange(HORIZON)
    x = gbm.features(demand, 600, np.zeros(HORIZON, int), step)
    same_weekday_last_week = x[:, 12]
    assert same_weekday_last_week.tolist() == ((600 + step) % 7).tolist()
    units[0] = np.arange(700)
    x = gbm.features(demand, 600, np.zeros(HORIZON, int), step)
    assert x[5, 15] == 600 + 5 - 364


def test_seasonal_naive_repeats_last_week():
    units = np.tile([0, 1, 2, 3, 4, 5, 6], (1, 60)).astype(np.int16)
    out = baselines.seasonal_naive(units, np.array([0]))
    assert out[0, :, 1].tolist() == [0, 1, 2, 3, 4, 5, 6] * 2
    assert (out[0, :, 0] == out[0, :, 2]).all()  # chuỗi lặp hoàn hảo → sai số mùa vụ bằng 0


def test_tsb_fades_after_sales_stop_but_croston_does_not():
    units = np.zeros((1, 400), np.int16)
    units[0, :300] = 3
    first = np.array([0])
    assert baselines.tsb(units, first)[0, 0, 1] == 0
    assert baselines.croston(units, first)[0, 0, 1] > 0


def test_count_quantiles_match_poisson_and_widen_with_dispersion():
    mean = np.array([4.0, 4.0])
    poisson, wide = baselines.count_quantiles(mean, np.array([1.0, 5.0]))
    assert poisson.tolist() == [2, 4, 7]
    assert wide[2] > poisson[2]


def test_chronos_leaves_products_without_history_at_zero(demand, pipeline):
    """US-3.5 AC1: dưới 30 ngày lịch sử thì không đưa vào model."""
    assert (forecast("chronos2", demand, 700, pipeline=pipeline)[59] == 0).all()


def test_choice_needs_a_win_over_seasonal_naive():
    """US-3.5 AC3: nhóm không có model thắng thì để trống, không lấy model "gần thắng"."""
    row = lambda wql, wins: {"wql": {"value": wql}, "beats_reference": wins}  # noqa: E731
    assert choose({
        "regular": {"models": {"tsb": row(0.5, True), "chronos2": row(0.4, True), "zero": row(0.1, True)}},
        "sparse": {"models": {"tsb": row(0.9, False), "chronos2": row(0.95, False)}},
    }) == {"regular": "chronos2", "sparse": None}
