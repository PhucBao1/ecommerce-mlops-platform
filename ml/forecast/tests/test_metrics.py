import numpy as np
import pytest

from demand_forecast.metrics import per_product, summarise


def constant(p10, p50, p90, n=1):
    return np.tile(np.array([p10, p50, p90], np.float32), (n, 14, 1))


def test_wql_mase_and_fill_rate_by_hand():
    """US-3.5 AC3: metric chọn model."""
    actual = np.full((1, 14), 10, np.float32)
    parts = {"seasonal_naive": per_product(actual, constant(8, 9, 9), np.array([2.0]))}
    r = summarise(parts, np.array([0]), np.array([0]), "seasonal_naive", replicates=10)["seasonal_naive"]
    assert r["wql_p10"]["value"] == pytest.approx(2 * 0.1 * 2 / 10)
    assert r["wql_p50"]["value"] == pytest.approx(2 * 0.5 * 1 / 10)
    assert r["wql_p90"]["value"] == pytest.approx(2 * 0.9 * 1 / 10)
    assert r["mase"]["value"] == pytest.approx(0.5)
    assert r["fill_rate_sum_p90"]["value"] == pytest.approx(0.9)
    assert r["full_rate_sum_p90"]["value"] == 0
    assert not r["beats_reference"]


def test_mase_skips_products_with_constant_history():
    actual = np.ones((2, 14), np.float32)
    part = per_product(actual, constant(0, 0, 0, 2), np.array([0.0, 1.0]))
    assert part["mase_n"].tolist() == [0, 1] and part["mase"].tolist() == [0, 1]


def test_fill_rate_is_compared_at_the_same_total_stock():
    actual = np.array([[1.0] * 14, [3.0] * 14], np.float32)
    ones = np.ones(2)
    right = np.concatenate([constant(0, 1, 1), constant(0, 3, 3)])
    parts = {
        "seasonal_naive": per_product(actual, constant(0, 1, 2, 2), ones),  # chia đều hai món
        "right": per_product(actual, right, ones),
        "right_but_tiny": per_product(actual, right / 10, ones),
    }
    assert parts["right"]["equal_filled"].sum() == pytest.approx(56)
    assert parts["right_but_tiny"]["equal_filled"].sum() == pytest.approx(56, rel=1e-4)
    assert parts["seasonal_naive"]["equal_filled"].sum() == pytest.approx(56)
    lopsided = per_product(actual, np.concatenate([constant(0, 3, 3), constant(0, 1, 1)]), ones)
    assert lopsided["equal_filled"].sum() == pytest.approx(14 + 21)


def test_beating_the_reference_needs_the_whole_interval():
    rng = np.random.default_rng(1)
    actual = rng.poisson(5, (300, 14)).astype(np.float32)
    ones, ids = np.ones(300), np.arange(300)
    parts = {
        "seasonal_naive": per_product(actual, constant(0, 9, 12, 300), ones),
        "better": per_product(actual, constant(2, 5, 8, 300), ones),
        "same": per_product(actual, constant(0, 9, 12, 300), ones),
    }
    r = summarise(parts, ids, ids % 3, "seasonal_naive", replicates=100)
    assert r["better"]["beats_reference"] and r["better"]["origins_won"] == 3
    assert not r["same"]["beats_reference"] and r["same"]["wql_vs_seasonal_naive"]["ci95"] == [1, 1]
