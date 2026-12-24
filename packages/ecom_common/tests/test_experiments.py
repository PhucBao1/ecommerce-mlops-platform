"""US-0.9 AC2: gán nhóm ổn định theo (thí nghiệm, unit); hai thí nghiệm khác salt độc lập nhau."""

from collections import Counter

import pytest
from pydantic import ValidationError

from ecom_common.experiments import Experiment, assign, assignments, bucket, load_experiments

USERS = [f"user-{i}" for i in range(20_000)]


def exp(id_="search-ranker-v1", salt="7f3a9c1e", **kw) -> Experiment:
    return Experiment(id=id_, salt=salt, allocation=kw.pop("allocation", {"control": 50, "treatment": 50}), **kw)


def test_bucket_matches_design_formula():
    """int(sha256(salt + ":" + unit_id)[:8], 16) % 10000 — đổi công thức là đổi nhóm của mọi user."""
    import hashlib

    expected = int(hashlib.sha256(b"7f3a9c1e:u-42").hexdigest()[:8], 16) % 10000
    assert bucket("7f3a9c1e", "u-42") == expected


def test_us_0_9_ac2_same_user_same_experiment_same_variant():
    e = exp()
    for u in USERS[:500]:
        first = assign(e, u)
        assert all(assign(e, u) == first for _ in range(5))
    # Nạp lại cấu hình (process khác) vẫn ra cùng kết quả: chỉ phụ thuộc salt + unit_id
    assert [assign(exp(), u) for u in USERS[:500]] == [assign(e, u) for u in USERS[:500]]


def test_us_0_9_ac2_two_experiments_different_salt_are_independent():
    a, b = exp("a-v1", salt="11111111aa"), exp("b-v1", salt="22222222bb")
    pairs = Counter((assign(a, u), assign(b, u)) for u in USERS)
    n = len(USERS)
    # Kiểm chi-bình-phương 2x2: độc lập → chi2 nhỏ (ngưỡng 10.83 ứng với p = 0.001, 1 bậc tự do)
    rows = {va: sum(c for (x, _), c in pairs.items() if x == va) for va in ("control", "treatment")}
    cols = {vb: sum(c for (_, y), c in pairs.items() if y == vb) for vb in ("control", "treatment")}
    chi2 = sum(
        (pairs[(va, vb)] - rows[va] * cols[vb] / n) ** 2 / (rows[va] * cols[vb] / n)
        for va in rows
        for vb in cols
    )
    assert chi2 < 10.83
    # Đối chứng: cùng salt thì hai "thí nghiệm" trùng hệt nhau — đúng lỗi md5 dùng chung cũ
    same = exp("c-v1", salt="11111111aa")
    assert all(assign(a, u) == assign(same, u) for u in USERS[:1000])


def test_allocation_proportions():
    e = exp(allocation={"control": 90, "treatment": 10})
    share = Counter(assign(e, u) for u in USERS)["treatment"] / len(USERS)
    assert 0.09 < share < 0.11


def test_traffic_pct_keeps_variant_ratio():
    e = exp(traffic_pct=20)
    got = Counter(assign(e, u) for u in USERS)
    assert 0.18 < (len(USERS) - got[None]) / len(USERS) < 0.22
    assert 0.45 < got["control"] / (got["control"] + got["treatment"]) < 0.55


@pytest.mark.parametrize(
    "allocation", [{"control": 100}, {"control": 60, "treatment": 50}, {"control": 0, "treatment": 100}]
)
def test_invalid_allocation_rejected(allocation):
    with pytest.raises(ValidationError):
        exp(allocation=allocation)


def test_assignments_filters_by_unit_and_surface():
    by_user = exp("u-v1", salt="aaaaaaaa1", surfaces=["storefront.search"])
    by_session = exp("s-v1", salt="bbbbbbbb2", unit="session_id")
    exps = [by_user, by_session]
    anon = dict(assignments(exps, {"user_id": None, "session_id": "sess-1"}))
    assert set(anon) == {"s-v1"}
    logged_in = dict(assignments(exps, {"user_id": "u-1", "session_id": "sess-1"}, surface="storefront.home"))
    assert set(logged_in) == {"s-v1"}  # u-v1 chỉ chạy ở storefront.search
    assert set(dict(assignments(exps, {"user_id": "u-1", "session_id": "s"}, surface="storefront.search"))) == {
        "u-v1",
        "s-v1",
    }


def test_load_experiments_skips_examples_and_rejects_duplicate_salt(tmp_path):
    (tmp_path / "_example.yaml").write_text("id: x\nsalt: zzzzzzzz\nallocation: {a: 50, b: 50}\n")
    (tmp_path / "one.yaml").write_text("id: one-v1\nsalt: 12345678ab\nhypothesis: h\nallocation: {a: 50, b: 50}\n")
    assert [e.id for e in load_experiments(tmp_path)] == ["one-v1"]
    (tmp_path / "two.yaml").write_text("id: two-v1\nsalt: 12345678ab\nallocation: {a: 50, b: 50}\n")
    with pytest.raises(ValueError, match="salt"):
        load_experiments(tmp_path)


def test_repo_experiment_configs_are_valid():
    from pathlib import Path

    import yaml

    directory = Path(__file__).resolve().parents[3] / "configs" / "experiments"
    load_experiments(directory)
    # File mẫu cũng phải đúng khung để chép ra dùng được
    Experiment.model_validate(yaml.safe_load((directory / "_example.yaml").read_text()))


def test_anonymous_unit_params_and_stop(tmp_path):
    from ecom_common.experiments import choose

    text = """
id: e1
salt: "0123456789abcdef"
unit: anonymous_id
allocation: {control: 50, treatment: 50}
params: {control: {k: 1}, treatment: {k: 2}}
"""
    (tmp_path / "e1.yaml").write_text(text)
    exps = load_experiments(tmp_path)
    choice = choose(exps, "e1", {"anonymous_id": "v1", "user_id": "u1"})
    assert choice.unit_id == "v1" and choice.params == {"k": 1 if choice.variant == "control" else 2}
    assert choose(exps, "e1", {"anonymous_id": None, "user_id": "u1"}) is None  # không có cookie: ngoài thí nghiệm
    (tmp_path / "e1.yaml").write_text(text + "status: stopped\n")
    assert load_experiments(tmp_path) == [] and len(load_experiments(tmp_path, include_stopped=True)) == 1


def test_running_experiment_cannot_change():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from tools.check_experiments import violations

    old = {"a.yaml": {"id": "a", "salt": "s", "allocation": {"c": 50, "t": 50}}}
    assert violations(old, {"a.yaml": {**old["a.yaml"], "status": "stopped"}}) == []
    assert violations(old, {"a.yaml": {**old["a.yaml"], "allocation": {"c": 90, "t": 10}}}) == ["a.yaml: đổi `allocation`"]
    assert len(violations(old, {})) == 1
    assert len(violations({"a.yaml": {"id": "a", "status": "stopped"}}, {"a.yaml": {"id": "a"}})) == 1
