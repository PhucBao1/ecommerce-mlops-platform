"""Job `rees46_backfill`: hành vi REES46 → sản phẩm của catalog (data-foundation 4.3, 4.6). Không đi qua Kafka.

    scripts/spark_local.sh rees46_backfill.py --events data/dev/rees46_events.parquet \\
        --catalog data/dev/catalog_subset.parquet --warehouse data/dev/warehouse \\
        --report data/dev/rees46_report.json --sessions data/dev/replay_sessions.jsonl

Ghi `silver.rees46_product_map`, `silver.behavior_events`, `gold.fct_sessions`, `gold.fct_funnel_daily`, báo cáo
trước/sau ánh xạ (US-1.14 AC1), và một mẫu phiên cho simulator. Chạy lại thì thay phần của REES46.
"""

import argparse
import csv
import json
import logging
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from spark_jobs.spark.session import create_local_session, create_spark_session

logger = logging.getLogger(__name__)
SOURCE = "rees46_backfill"
SEPARATOR = " > "


def load_category_map(path: Path) -> dict[str, list[str]]:
    with path.open(encoding="utf-8") as f:
        return {r["rees46_category"]: r["amazon_paths"].split("|") for r in csv.DictReader(f)}


def nearest_rule(code: str | None, rules: dict) -> str | None:
    """Quy tắc cụ thể nhất: `computers.components.hdd` trước `computers.components`."""
    while code and code not in rules:
        code = code.rpartition(".")[0]
    return code or None


def _percentile(partition: str, price: str):
    return F.percent_rank().over(Window.partitionBy(partition).orderBy(price))


def map_products(spark: SparkSession, events: DataFrame, catalog: DataFrame, rules: dict[str, list[str]]) -> DataFrame:
    """(rees46_product_id, rule, parent_asin, method, price_pct_gap). Nhiều sản phẩm REES46 vào một là bình thường."""
    codes = [r[0] for r in events.select("category_code").distinct().collect()]
    pairs = [(c, r) for c in codes if (r := nearest_rule(c, rules))]
    code_rules = spark.createDataFrame(pairs, "category_code string, rule string")
    theirs = (events.join(F.broadcast(code_rules), "category_code").where("price_cents > 0")
              .groupBy("rees46_product_id").agg(F.first("rule").alias("rule"), F.expr("percentile_approx(price_cents, 0.5)").alias("p"),
                                                F.lower(F.first("brand", ignorenulls=True)).alias("brand"))
              .withColumn("pct", _percentile("rule", "p")))

    paths = spark.createDataFrame([(r, p) for r, ps in rules.items() for p in ps], "rule string, path string")
    text = catalog.select("parent_asin", "price_cents", F.lower("brand").alias("our_brand"),
                          F.concat_ws(SEPARATOR, "category_path").alias("full_path"))
    ours = (text.join(F.broadcast(paths), (F.col("full_path") == F.col("path")) | F.col("full_path").startswith(
                F.concat("path", F.lit(SEPARATOR)))).dropDuplicates(["rule", "parent_asin"])
            .withColumn("our_pct", _percentile("rule", "price_cents")).select("rule", "parent_asin", "our_brand", "our_pct"))

    best = Window.partitionBy("rees46_product_id").orderBy(F.desc("same_brand"), "gap", "parent_asin")
    return (theirs.join(F.broadcast(ours), "rule")
            .withColumn("same_brand", F.coalesce(F.col("brand") == F.col("our_brand"), F.lit(False)))
            .withColumn("gap", F.abs(F.col("pct") - F.col("our_pct")))
            .withColumn("rank", F.row_number().over(best)).where("rank = 1")
            .select("rees46_product_id", "rule", "parent_asin",
                    F.when(F.col("same_brand"), "brand_price").otherwise("price").alias("method"),
                    F.round("gap", 4).alias("price_pct_gap")))


def funnel(events: DataFrame) -> dict:
    """Phễu theo phiên: phiên có xem → có thêm giỏ → có mua."""
    flags = events.groupBy("session_id").agg(*(F.max(F.col("event_type") == t).alias(t) for t in ("view", "cart", "purchase")))
    row = flags.agg(F.count("*").alias("sessions"), *(F.sum(F.col(t).cast("int")).alias(t) for t in ("view", "cart", "purchase"))).first()
    n = row["sessions"] or 1
    return {"sessions": row["sessions"], "view_rate": round(row["view"] / n, 4), "cart_rate": round(row["cart"] / n, 4),
            "purchase_rate": round(row["purchase"] / n, 4)}


def build_events(raw: DataFrame, product_map: DataFrame) -> DataFrame:
    identity = F.concat_ws("|", "ts", "event_type", "rees46_product_id", "user_id", "session_id")
    return (raw.join(product_map.select("rees46_product_id", "parent_asin"), "rees46_product_id").select(
        F.concat(F.lit("rs_"), F.substring(F.sha2(identity, 256), 1, 24)).alias("event_id"), F.lit(SOURCE).alias("source"),
        F.to_timestamp("ts").alias("occurred_at"), "event_type", "user_id", "session_id",
        F.concat(F.lit("prd_"), F.lower("parent_asin")).alias("product_id")))


def build_sessions(events: DataFrame) -> DataFrame:
    count = {t: F.sum((F.col("event_type") == t).cast("int")).alias(f"{t}s") for t in ("view", "cart", "purchase")}
    return events.groupBy("source", "session_id").agg(
        F.first("user_id").alias("user_id"), F.min("occurred_at").alias("started_at"), F.max("occurred_at").alias("ended_at"),
        *count.values(), F.countDistinct("product_id").alias("products"))


def build_funnel(sessions: DataFrame) -> DataFrame:
    return sessions.groupBy("source", F.to_date("started_at").alias("date")).agg(
        F.count("*").alias("sessions"), *(F.sum((F.col(c) > 0).cast("int")).alias(f"{c}_sessions") for c in ("views", "carts", "purchases")))


def replay_sessions(events: DataFrame, limit: int) -> list[dict]:
    """Mẫu phiên giữ nguyên tỉ lệ mua tự nhiên; băm session_id nên lần nào cũng ra cùng mẫu."""
    grouped = events.groupBy("session_id", "user_id").agg(
        F.sort_array(F.collect_list(F.struct("occurred_at", "event_type", "product_id"))).alias("steps"))
    rows = grouped.where(F.size("steps") <= 30).orderBy(F.xxhash64("session_id")).limit(limit).collect()
    return [{"visitor": r["user_id"], "steps": [[s["event_type"], s["product_id"], int((s["occurred_at"] - r["steps"][0]["occurred_at"]).total_seconds())]
                                               for s in r["steps"]]} for r in rows]


def save(spark: SparkSession, frame: DataFrame, table: str, *, day: str | None = None) -> None:
    """Thay toàn bộ phần của REES46, giữ dữ liệu nguồn khác trong cùng bảng."""
    parts = ["source"] if "source" in frame.columns else []
    frame.createOrReplaceTempView("incoming")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {table} USING iceberg "
              + (f"PARTITIONED BY ({', '.join(parts + ([f'days({day})'] if day else []))}) " if parts else "")
              + "TBLPROPERTIES ('format-version'='2') AS SELECT * FROM incoming WHERE false")
    keys = [*parts, *([day] if day else [])]
    (frame.sort(*keys) if keys else frame).writeTo(table).option("fanout-enabled", "true").overwrite(
        F.col("source") == SOURCE if parts else F.lit(True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", required=True)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--category-map", type=Path, default=Path("configs/data/rees46_amazon_category_map.csv"))
    parser.add_argument("--warehouse")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--sessions", type=Path, required=True)
    parser.add_argument("--session-count", type=int, default=20_000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    spark = create_local_session("rees46_backfill", args.warehouse) if args.warehouse else create_spark_session()
    for namespace in ("silver", "gold"):
        spark.sql(f"CREATE NAMESPACE IF NOT EXISTS lakehouse.{namespace}")

    source = spark.read.parquet(args.events)
    raw, catalog = source.dropDuplicates(), spark.read.parquet(args.catalog)
    rules = load_category_map(args.category_map)
    save(spark, map_products(spark, raw, catalog, rules), "lakehouse.silver.rees46_product_map")
    product_map = spark.table("lakehouse.silver.rees46_product_map")
    save(spark, build_events(raw, product_map), "lakehouse.silver.behavior_events", day="occurred_at")
    events = spark.table("lakehouse.silver.behavior_events").where(F.col("source") == SOURCE)
    save(spark, build_sessions(events), "lakehouse.gold.fct_sessions", day="started_at")
    save(spark, build_funnel(spark.table("lakehouse.gold.fct_sessions").where(F.col("source") == SOURCE)), "lakehouse.gold.fct_funnel_daily")

    read, unique, kept = source.count(), raw.count(), events.count()
    products, used = catalog.count(), events.select("product_id").distinct().count()
    methods = {r["method"]: r["count"] for r in product_map.groupBy("method").count().collect()}
    report = {
        "events": {"read": read, "duplicates": read - unique, "kept": kept, "kept_rate": round(kept / unique, 4),
                   "no_category": raw.where("category_code IS NULL").count()},
        "funnel_before": funnel(raw), "funnel_after": funnel(events),
        "catalog": {"products": products, "with_behavior": used, "coverage": round(used / products, 4)},
        "product_map": {"rees46_products": sum(methods.values()), "methods": methods,
                        "median_price_pct_gap": product_map.approxQuantile("price_pct_gap", [0.5], 0.001)[0]},
    }
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    args.sessions.write_text("".join(json.dumps(s) + "\n" for s in replay_sessions(events, args.session_count)))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    spark.stop()


if __name__ == "__main__":
    main()
