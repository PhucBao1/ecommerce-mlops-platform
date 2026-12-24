"""Job `experiment_results`: `bronze.events` → `gold.experiment_results` và file JSON cho service experiment.

    spark-submit experiment_results.py --warehouse data/dev/warehouse --out data/dev/experiment_results [--simulated]

Theo tracking-and-experiment 4.4: chỉ tính đơn vị đã exposure, chỉ tính hành vi **sau** exposure đầu tiên, kiểm
SRM trước, metric gộp theo đơn vị rồi mới so sánh. `--simulated` phân tích riêng dữ liệu simulator; mặc định loại nó.
"""

import argparse
import json
import logging
import math
from datetime import datetime, timezone
from pathlib import Path

import yaml
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from spark_jobs.experiments.stats import SRM_P_VALUE, Totals, compare, srm_p_value, verdict
from spark_jobs.spark.session import create_local_session, create_spark_session
from spark_jobs.writers.iceberg_writer import write_iceberg_table

LOWER_IS_BETTER = {"zero_result_rate", "search_latency_ms"}
TOTALS = ("n", "x", "y", "xx", "yy", "xy")


def _payload(events: DataFrame, event_type: str, **fields: str) -> DataFrame:
    """Cột payload cần dùng: {tên cột: "đường dẫn kiểu"}."""
    columns = []
    for name, spec in fields.items():
        path, kind = spec.split()
        columns.append(F.get_json_object("payload", f"$.{path}").cast(kind).alias(name))
    return events.where(F.col("event_type") == event_type).select(
        F.col("anonymous_id").alias("unit_id"), "user_id", "occurred_at", *columns)


def exposures(events: DataFrame, experiment_id: str) -> tuple[DataFrame, int]:
    """(đơn vị, biến thể, lần đầu; số đơn vị thấy nhiều hơn một biến thể — bị loại)."""
    seen = (_payload(events.drop("anonymous_id").withColumn("anonymous_id", F.get_json_object("payload", "$.unit_id")),
                     "experiment.exposure.logged", experiment_id="experiment_id string", variant="variant string")
            .where(F.col("experiment_id") == experiment_id)
            .groupBy("unit_id").agg(F.countDistinct("variant").alias("variants"), F.first("variant").alias("variant"),
                                    F.min("occurred_at").alias("first_at"), F.max("occurred_at").alias("last_at")))
    mixed = seen.where("variants > 1").count()
    return seen.where("variants = 1").drop("variants"), mixed


def search_facts(events: DataFrame) -> DataFrame:
    """Một dòng mỗi lần tìm kiếm (trang đầu)."""
    served = _payload(events, "search.query.served", request="search_request_id string", total="total int",
                      offset="offset int", latency="latency_ms double").where("offset = 0").drop("user_id")
    clicks = _payload(events, "track.search_result.clicked", request="search_request_id string", position="position int")
    joined = served.join(clicks.select("request", "position", F.col("occurred_at").alias("clicked_at")), "request", "left")
    quick = F.col("clicked_at") <= F.col("occurred_at") + F.expr("INTERVAL 30 SECONDS")
    return joined.groupBy("request", "unit_id", "occurred_at", "total", "latency").agg(
        F.max(F.coalesce(quick, F.lit(False)).cast("double")).alias("success"),
        F.sum((F.coalesce("position", F.lit(99)) <= 10).cast("double")).alias("top10"))


def reco_facts(events: DataFrame) -> DataFrame:
    """Một dòng mỗi khối gợi ý trang chủ đã hiện ra."""
    shown = (_payload(events, "track.recommendation.impressed", request="recommendation_id string", slot="slot string")
             .where("slot = 'home.for_you'").dropDuplicates(["request"]))
    clicked = _payload(events, "track.recommendation.clicked", request="recommendation_id string").select("request").distinct()
    return shown.join(clicked.withColumn("clicked", F.lit(1.0)), "request", "left").fillna(0.0, ["clicked"])


def order_facts(events: DataFrame) -> DataFrame:
    """Đơn đã xác nhận, quy về trình duyệt mà người mua dùng gần nhất trước khi đặt."""
    orders = _payload(events, "order.order.confirmed", order_id="order_id string", cents="total_cents double").select(
        "order_id", "cents", "user_id", F.col("occurred_at").alias("ordered_at")).dropDuplicates(["order_id"])
    seen = events.where("event_type LIKE 'track.%' AND user_id IS NOT NULL AND anonymous_id IS NOT NULL").select(
        "user_id", F.col("anonymous_id").alias("unit_id"), "occurred_at")
    # Event giao diện đi theo lô 5 giây nên có thể ghi giờ sau lúc đơn được xác nhận một chút
    near = orders.join(seen, "user_id").where(F.col("occurred_at") <= F.col("ordered_at") + F.expr("INTERVAL 1 MINUTE"))
    return near.groupBy("order_id", "cents", "ordered_at").agg(F.max_by("unit_id", "occurred_at").alias("unit_id")).select(
        "unit_id", "cents", F.col("ordered_at").alias("occurred_at"))


def _per_event(facts: DataFrame, x) -> DataFrame:
    return facts.select("unit_id", "occurred_at", x.cast("double").alias("x"), F.lit(1.0).alias("y"))


def metric_rows(events: DataFrame, name: str) -> tuple[DataFrame, bool]:
    """(đơn vị, thời điểm, tử, mẫu; mẫu có phải là số đơn vị không)."""
    if name.startswith("search_") or name == "zero_result_rate":
        facts = search_facts(events)
        x = {"search_success_rate": F.col("success"), "search_ctr_at_10": F.col("top10"),
             "zero_result_rate": F.col("total") == 0, "search_latency_ms": F.col("latency")}[name]
        return _per_event(facts, x), False
    if name == "reco_ctr":
        return _per_event(reco_facts(events), F.col("clicked")), False
    if name in ("order_conversion", "gmv_per_unit"):
        return _per_event(order_facts(events), F.lit(1.0) if name == "order_conversion" else F.col("cents") / 100), True
    raise ValueError(f"Chưa biết tính metric {name}")


def totals(units: DataFrame, rows: DataFrame, *, name: str, per_unit: bool) -> dict[str, Totals]:
    after = units.join(rows, "unit_id", "left").where("occurred_at IS NULL OR occurred_at >= first_at - INTERVAL 5 SECONDS")
    # Đơn vị chỉ có hành vi trước exposure bị lọc hết dòng ở trên → nối lại để vẫn đếm là 0
    grouped = units.select("unit_id", "variant").join(
        after.groupBy("unit_id").agg(F.sum("x").alias("x"), F.sum("y").alias("y")), "unit_id", "left").fillna(0.0, ["x", "y"])
    if per_unit:
        x = F.least("x", F.lit(1.0)) if name == "order_conversion" else F.col("x")
        grouped = grouped.withColumn("x", x).withColumn("y", F.lit(1.0))
    sums = grouped.groupBy("variant").agg(F.count("*").alias("n"), F.sum("x").alias("x"), F.sum("y").alias("y"),
                                          F.sum(F.col("x") ** 2).alias("xx"), F.sum(F.col("y") ** 2).alias("yy"),
                                          F.sum(F.col("x") * F.col("y")).alias("xy")).collect()
    return {r["variant"]: Totals(**{k: r[k] for k in TOTALS}) for r in sums}


def _change(text) -> float:
    return float(str(text).rstrip("%")) / 100


def analyze(events: DataFrame, config: dict, *, simulated: bool) -> dict | None:
    """Kết quả một thí nghiệm; None nếu chưa có exposure."""
    if stopped_at := config.get("stopped_at"):
        # Dừng rồi thì mọi người dùng cùng một bản; tính tiếp hành vi sau đó sẽ kéo hiệu ứng về 0
        events = events.where(F.col("occurred_at") < F.lit(str(stopped_at)).cast("timestamp"))
    units, mixed = exposures(events, config["id"])
    units = units.cache()
    span = units.agg(F.min("first_at").alias("a"), F.max("last_at").alias("b")).first()
    if span["a"] is None:
        return None
    observed = {v: 0 for v in config["allocation"]} | {r["variant"]: r["count"] for r in units.groupBy("variant").count().collect()}
    p, days = srm_p_value(observed, config["allocation"]), math.ceil(max((span["b"] - span["a"]).total_seconds(), 1) / 86400)
    warnings = []
    if p < SRM_P_VALUE:
        warnings.append(f"KHÔNG DÙNG ĐƯỢC: tỉ lệ nhóm lệch so với cấu hình (SRM, p = {p:.1e}). Tìm lỗi chia nhóm trước.")
    if mixed:
        warnings.append(f"{mixed} đơn vị thấy nhiều hơn một biến thể, đã loại.")
    if days < config["min_duration_days"]:
        warnings.append(f"Mới chạy {days} ngày, tối thiểu {config['min_duration_days']} ngày: chưa đủ để quyết định.")
    if simulated:
        warnings.append("Dữ liệu mô phỏng: cho thấy hệ thống đo đúng, không cho biết khách thật thích gì.")

    spec = config["metrics"]
    wanted = [(spec["primary"], "primary", None), *((m, "secondary", None) for m in spec.get("secondary", [])),
              *((m, "guardrail", _change(limit)) for m, limit in spec.get("guardrails", {}).items())]
    control, *others = config["allocation"]
    metrics = []
    for name, role, limit in wanted:
        rows, per_unit = metric_rows(events, name)
        by_variant = totals(units, rows, name=name, per_unit=per_unit)
        for variant in others:
            if control not in by_variant or variant not in by_variant:
                continue
            effect = compare(by_variant[control], by_variant[variant])
            if effect["control"] is not None:
                metrics.append({"metric": name, "role": role, "variant": variant, **effect,
                                "verdict": verdict(effect, lower_is_better=name in LOWER_IS_BETTER, guardrail=limit)})
    units.unpersist()
    return {"experiment_id": config["id"], "usable": p >= SRM_P_VALUE, "warnings": warnings, "srm_p_value": p,
            "units": observed, "unit": config["unit"], "days": days, "simulated": simulated,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "metrics": metrics}


def run(spark: SparkSession, events: DataFrame, configs: list[dict], *, simulated: bool) -> list[dict]:
    clean = events.where(F.col("simulated") == simulated).dropDuplicates(["event_id"]).cache()
    results = [analyze(clean, c, simulated=simulated) for c in configs if c["unit"] == "anonymous_id" and "metrics" in c]
    clean.unpersist()
    return [r for r in results if r]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--experiments", type=Path, default=Path("configs/experiments"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--warehouse")
    parser.add_argument("--simulated", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    spark = create_local_session("experiment_results", args.warehouse) if args.warehouse else create_spark_session()
    configs = [yaml.safe_load(p.read_text()) for p in sorted(args.experiments.glob("*.yaml")) if not p.name.startswith("_")]
    results = run(spark, spark.table("lakehouse.bronze.events"), configs, simulated=args.simulated)
    args.out.mkdir(parents=True, exist_ok=True)
    for r in results:
        (args.out / f"{r['experiment_id']}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(r, ensure_ascii=False, indent=2))
    rows = [(r["generated_at"][:10], r["experiment_id"], r["simulated"], r["usable"], r["srm_p_value"], r["days"],
             json.dumps(r["units"]), m["metric"], m["role"], m["variant"], m["control"], m["value"], m["relative_change"],
             m["ci_low"], m["ci_high"], m["p_value"], m["verdict"]) for r in results for m in r["metrics"]]
    if rows:
        spark.sql("CREATE NAMESPACE IF NOT EXISTS lakehouse.gold")
        table = spark.createDataFrame(rows, """run_date string, experiment_id string, simulated boolean, usable boolean,
            srm_p_value double, days int, units string, metric string, role string, variant string, control double, value double,
            relative_change double, ci_low double, ci_high double, p_value double, verdict string""")
        write_iceberg_table(spark, table, "lakehouse.gold.experiment_results", "run_date")
    spark.stop()


if __name__ == "__main__":
    main()
