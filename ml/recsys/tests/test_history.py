"""Two-tower theo lịch sử: chia theo thời gian, không lộ đích, baseline, bản NumPy khớp PyTorch (US-1.5 AC3)."""

import numpy as np
import pytest
import torch
from recsys.history import baselines
from recsys.history.data import (
    HISTORY,
    Interactions,
    Items,
    eval_set,
    history_window,
    next_item_pairs,
    trend_by_period,
)
from recsys.history.evaluate import K, evaluate, lift, top_k
from recsys.history.model import HistoryTwoTower, score


def interactions(*rows):
    user, item, day, positive = zip(*rows)
    return Interactions(np.array(user, np.int32), np.array(item, np.int32), np.array(day, np.int32), np.array(positive))


X = interactions((0, 3, 10, True), (0, 5, 20, True), (0, 7, 30, True), (1, 5, 5, True), (1, 3, 25, False), (2, 9, 30, True))


def test_pairs_only_look_back_within_one_user():
    target, length = next_item_pairs(X)
    assert X.item[target].tolist() == [5, 7, 3]
    window = history_window(X.item, target, length)
    assert window.shape == (3, HISTORY)
    assert window[1, :3].tolist() == [5, 3, -1]  # gần nhất trước
    assert window[2, :2].tolist() == [5, -1]     # không lẫn sang người trước


def test_eval_set_splits_by_time():
    data = eval_set(X, 15, 40, users=10)
    assert len(data.truth) == 1  # người 1 không thích gì sau mốc, người 2 không có lịch sử
    assert data.truth[0].tolist() == [5, 7]
    assert data.history[0, :2].tolist() == [3, -1] and data.seen[0].tolist() == [3]


def test_trend_for_a_sample_excludes_its_own_period():
    period, trend = trend_by_period(X, 31, 2, 12, days=10)
    assert period.tolist() == [2, 1, 0, 2, 0, 0]
    assert trend[0, 7] == pytest.approx(np.log(2)) and trend[1, 7] == 0  # mẫu ở kỳ 0 dùng kỳ 1
    assert trend[0, 3] == 0  # đánh giá thấp không tính là phổ biến


def test_cooccurrence_counts_people():
    x = interactions((0, 1, 1, True), (0, 2, 2, True), (1, 1, 1, True), (1, 2, 2, True), (1, 3, 3, True), (2, 4, 1, True))
    pairs = baselines.cooccurrence(x, 5).toarray()
    assert pairs[1, 2] == pairs[2, 1] == 2 and pairs[1, 3] == 1 and pairs[4].sum() == 0 and pairs[1, 1] == 0


def test_metrics_and_seen_items_are_removed():
    scores = np.tile(np.arange(40, 0, -1, dtype=np.float32), (2, 1))
    top = top_k(scores, [np.array([0]), np.array([], int)])
    assert top[0, 0] == 1 and top[1, 0] == 0 and top.shape == (2, K)
    data = eval_set(X, 15, 40, users=10)
    perfect = np.zeros((1, 40), np.float32)
    perfect[0, [5, 7]] = 1
    r = evaluate(lambda h: perfect, data, np.ones(40))
    assert r["recall"].tolist() == [1.0] and r["ndcg"].tolist() == pytest.approx([1.0])


def test_lift_interval_contains_estimate():
    rng = np.random.default_rng(0)
    base = rng.random(2000)
    r = lift(base * 1.1, base)
    assert r["low"] <= r["lift"] <= r["high"] and r["lift"] == pytest.approx(0.1)


def test_numpy_scoring_matches_torch():
    n = 30
    text = np.random.default_rng(0).normal(size=(n, 8)).astype(np.float32)
    model = HistoryTwoTower(Items([str(i) for i in range(n)], ["t"] * n, np.arange(n) % 4, np.arange(n) % 2, text,
                                   np.array(list("abcd")), np.array(list("ab"))), dim=16).eval()
    trend = np.log1p(np.arange(n, dtype=np.float32))
    history = np.full((2, HISTORY), -1)
    history[0, :3] = [4, 9, 1]
    history[1, 0] = 7
    with torch.no_grad():
        expected = model(torch.from_numpy(history), torch.from_numpy(np.tile(trend, (2, 1)))) / model.scale.exp()
    np.testing.assert_allclose(score(model.export(trend), history), expected.numpy(), atol=1e-5)
