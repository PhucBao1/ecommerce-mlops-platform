"""US-1.13: SRM chặn trước mọi con số (AC1), metric theo đơn vị với khoảng tin cậy 95% (AC2)."""

import json
from datetime import datetime, timedelta

import numpy as np
import pytest

from spark_jobs.experiments.stats import SRM_P_VALUE, Totals, compare, srm_p_value, verdict
from spark_jobs.jobs.experiment_results import run

ALLOCATION = {"control": 50, "treatment": 50}


def of(x, y) -> Totals:
    return Totals(len(x), x.sum(), y.sum(), (x * x).sum(), (y * y).sum(), (x * y).sum())


def searches(rng, n, rate):
    """Người dùng khác nhau về số lần tìm và về độ dễ bấm: các lượt của một người phụ thuộc nhau."""
    y = rng.integers(1, 12, n).astype(float)
    personal = rng.beta(2 * rate, 2 * (1 - rate), n)
    return rng.binomial(y.astype(int), personal).astype(float), y


def test_srm():
    assert srm_p_value({"control": 5000, "treatment": 5080}, ALLOCATION) > 0.05
    assert srm_p_value({"control": 5000, "treatment": 5400}, ALLOCATION) < SRM_P_VALUE
    assert srm_p_value({"control": 9000, "treatment": 1000}, {"control": 90, "treatment": 10}) == 1
    assert srm_p_value({"control": 500}, ALLOCATION) < SRM_P_VALUE  # một nhóm không có ai


def test_confidence_interval_covers_and_aa_is_calm():
    rng = np.random.default_rng(1)
    covered = false_alarms = naive_alarms = 0
    for _ in range(1000):
        a, b = searches(rng, 800, 0.3), searches(rng, 800, 0.3)
        e = compare(of(*a), of(*b))
        covered += e["ci_low"] <= 0 <= e["ci_high"]
        false_alarms += e["p_value"] < 0.05
        pa, pb = a[0].sum() / a[1].sum(), b[0].sum() / b[1].sum()
        naive_alarms += abs(pa - pb) > 1.96 * np.sqrt(pa * (1 - pa) / a[1].sum() + pb * (1 - pb) / b[1].sum())
    assert 930 <= covered <= 970 and 30 <= false_alarms <= 70
    assert naive_alarms > 150  # tính theo lượt thì báo động giả gấp nhiều lần: lý do phải tính theo đơn vị


def test_real_effect_is_found():
    rng = np.random.default_rng(2)
    effects = [compare(of(*searches(rng, 2000, 0.30)), of(*searches(rng, 2000, 0.36))) for _ in range(500)]
    assert 460 <= sum(e["ci_low"] <= 0.2 <= e["ci_high"] for e in effects) <= 490  # phủ ~95% cả khi có hiệu ứng thật
    e = effects[0]
    assert verdict(e, lower_is_better=False) == "better"
    assert verdict(e, lower_is_better=True) == "worse"


def test_interval_and_p_value_agree():
    """Metric lệch và ít mẫu (GMV): khoảng tin cậy loại 0 đúng khi p < 0,05, không bao giờ mâu thuẫn."""
    rng = np.random.default_rng(3)
    bounded = 0
    for _ in range(500):
        n = 50
        control, treatment = (rng.binomial(1, 0.12, n) * rng.lognormal(5, 1, n) for _ in range(2))
        e = compare(of(control, np.ones(n)), of(treatment, np.ones(n)))
        if e["ci_low"] is not None:
            bounded += 1
            assert (e["ci_low"] <= 0 <= e["ci_high"]) == (e["p_value"] >= 0.05)
        else:
            assert verdict(e, lower_is_better=False) == "inconclusive"
    assert bounded > 50


def test_schema_lookup_survives_spark_pickling():
    from pyspark import cloudpickle

    from spark_jobs.jobs.land_events import schema_lookup

    assert callable(cloudpickle.loads(cloudpickle.dumps(schema_lookup("http://registry"))))


def test_guardrail_needs_evidence():
    def judge(low, high, limit, lower_is_better):
        return verdict({"ci_low": low, "ci_high": high}, guardrail=limit, lower_is_better=lower_is_better)

    assert judge(-0.005, 0.02, -0.01, False) == "guardrail_ok"
    assert judge(-0.05, 0.05, -0.01, False) == "inconclusive"  # mẫu nhỏ không phải là an toàn
    assert judge(-0.09, -0.03, -0.01, False) == "guardrail_breached"
    assert judge(0.25, 0.4, 0.2, True) == "guardrail_breached"
    assert compare(Totals(0, 0, 0, 0, 0, 0), Totals(5, 1, 5, 1, 5, 1))["ci_low"] is None


T0 = datetime(2026, 12, 24, 9)
CONFIG = {"id": "e1", "unit": "anonymous_id", "allocation": ALLOCATION, "min_duration_days": 14, "metrics": {
    "primary": "search_success_rate", "secondary": ["zero_result_rate"], "guardrails": {"order_conversion": "-1%"}}}


class Log:
    def __init__(self):
        self.rows = []

    def add(self, kind, unit, seconds, user=None, simulated=True, **payload):
        self.rows.append((f"e{len(self.rows)}", kind, user, unit, T0 + timedelta(seconds=seconds), simulated, json.dumps(payload)))

    def frame(self, spark):
        return spark.createDataFrame(self.rows, "event_id string, event_type string, user_id string, anonymous_id string, "
                                                "occurred_at timestamp, simulated boolean, payload string")


def visit(log, unit, variant, *, clicked_after=None, at=0, **kw):
    log.add("experiment.exposure.logged", unit, at, experiment_id="e1", variant=variant, unit_id=unit, **kw)
    log.add("search.query.served", unit, at, search_request_id=f"r-{unit}-{at}", total=5, offset=0, latency_ms=20, **kw)
    if clicked_after is not None:
        log.add("track.search_result.clicked", unit, at + clicked_after, search_request_id=f"r-{unit}-{at}", position=1, **kw)


def test_pipeline_counts_units_not_impressions(spark):
    log = Log()
    # Một người tìm 10 lần, bấm cả 10; ba người còn lại mỗi người một lần
    for i in range(10):
        visit(log, "a", "control", clicked_after=5, at=i * 100)
    visit(log, "b", "control")
    visit(log, "c", "treatment", clicked_after=10)
    visit(log, "d", "treatment", clicked_after=45)          # quá 30 giây: không tính là thành công
    visit(log, "z", "control", simulated=False)             # người thật: không lẫn vào phân tích mô phỏng
    visit(log, "m", "control")
    visit(log, "m", "treatment", at=50)                     # nhảy nhóm: loại
    log.add("track.page.viewed", "c", 20, user="sim-1", page="/", referrer=None)
    log.add("order.order.confirmed", None, 60, user="sim-1", order_id="o1", total_cents=5000)
    log.rows.append(log.rows[-1])                           # event tới hai lần
    log.add("track.page.viewed", "d", -500, user="sim-2", page="/", referrer=None)
    log.add("order.order.confirmed", None, -400, user="sim-2", order_id="o2", total_cents=900)  # trước exposure
    [r] = run(spark, log.frame(spark), [CONFIG], simulated=True)

    assert r["units"] == {"control": 2, "treatment": 2} and any("1 đơn vị" in w for w in r["warnings"])
    m = {x["metric"]: x for x in r["metrics"]}
    assert (m["search_success_rate"]["control"], m["search_success_rate"]["value"]) == (pytest.approx(10 / 11), 0.5)
    assert (m["order_conversion"]["control"], m["order_conversion"]["value"]) == (0, 0.5)
    assert r["usable"] and any("14 ngày" in w for w in r["warnings"])


def test_stopped_experiment_ignores_later_events(spark):
    log = Log()
    for unit, variant in (("a", "control"), ("b", "control"), ("c", "treatment"), ("d", "treatment")):
        visit(log, unit, variant)
        log.add("search.query.served", unit, 600, search_request_id=f"late-{unit}", total=5, offset=0, latency_ms=900)
    latency = CONFIG | {"metrics": {"primary": "search_latency_ms"}}
    stopped_at = spark.sql(f"SELECT CAST(TIMESTAMP '{T0 + timedelta(seconds=300)}' AS string)").first()[0]
    [r] = run(spark, log.frame(spark), [latency | {"stopped_at": stopped_at}], simulated=True)
    assert r["metrics"][0]["control"] == 20
    [r] = run(spark, log.frame(spark), [latency], simulated=True)
    assert r["metrics"][0]["control"] == 460


def test_srm_marks_unusable(spark):
    log = Log()
    for i in range(60):
        visit(log, f"c{i}", "control")
    for i in range(15):
        visit(log, f"t{i}", "treatment")
    [r] = run(spark, log.frame(spark), [CONFIG], simulated=True)
    assert r["usable"] is False and r["warnings"][0].startswith("KHÔNG DÙNG ĐƯỢC")
    assert list(r).index("usable") < list(r).index("metrics")


def test_landing_decodes_confluent_message():
    from ecom_events import registry
    from ecom_events.envelope import Actor, build_envelope
    from ecom_events.producer import HEADER
    from spark_jobs.jobs.land_events import ENVELOPE, decode

    topic = "track.page.viewed.v1"
    event = build_envelope(topic, {"page": "/", "referrer": None}, producer="t", actor=Actor(type="user", id="anonymous"),
                           session_id="s-12345678", anonymous_id="sim-v1")
    row = dict(zip(ENVELOPE.names, decode(topic, HEADER.pack(0, 7) + registry.encode(event), lambda i: registry.schema_dict(topic))))
    assert row["simulated"] and row["anonymous_id"] == "sim-v1" and json.loads(row["payload"])["page"] == "/"
