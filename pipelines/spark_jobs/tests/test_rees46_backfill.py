"""US-1.14 AC1: ánh xạ REES46 vào catalog, giữ phễu và báo tỉ lệ rơi."""

import gzip
from pathlib import Path

import pytest

from spark_jobs.jobs import make_rees46_sample as sample
from spark_jobs.jobs.rees46_backfill import build_events, build_sessions, funnel, load_category_map, map_products, nearest_rule, replay_sessions, save

ROOT = Path(__file__).resolve().parents[3]
RULES = {"electronics.tv": ["E > TV"], "computers": ["E > PC"], "computers.hdd": ["E > Storage", "E > PC"]}


def test_most_specific_rule_wins():
    assert nearest_rule("computers.hdd", RULES) == "computers.hdd"
    assert nearest_rule("computers.mouse.pad", RULES) == "computers"
    assert nearest_rule("apparel.shoes", RULES) is None and nearest_rule(None, RULES) is None


def test_committed_map_is_well_formed():
    rules = load_category_map(ROOT / "configs/data/rees46_amazon_category_map.csv")
    assert len(rules) > 40 and all(" > " in p for paths in rules.values() for p in paths)


def test_mapping_prefers_brand_then_price(spark):
    catalog = spark.createDataFrame(
        [("CHEAP", 1000, "Acme", ["E", "TV"]), ("MID", 5000, "Bolt", ["E", "TV", "LED"]), ("DEAR", 9000, "Acme", ["E", "TV"]),
         ("OTHER", 9000, "Sony", ["E", "TVs"])], "parent_asin string, price_cents long, brand string, category_path array<string>")
    raw = spark.createDataFrame(
        [("2019-11-01 00:00:01", "view", "p1", "electronics.tv", "none", 100, "u1", "s1"),
         ("2019-11-01 00:00:02", "view", "p2", "electronics.tv", "ACME", 500, "u1", "s1"),
         ("2019-11-01 00:01:00", "purchase", "p3", "electronics.tv", None, 900, "u1", "s1"),
         ("2019-11-01 00:02:00", "view", "p4", "apparel.shoes", None, 900, "u2", "s2"),
         ("2019-11-01 00:03:00", "view", "p5", None, None, 900, "u2", "s2")],
        "ts string, event_type string, rees46_product_id string, category_code string, brand string, price_cents long, "
        "user_id string, session_id string")
    mapped = map_products(spark, raw, catalog, RULES)
    got = {r["rees46_product_id"]: (r["parent_asin"], r["method"]) for r in mapped.collect()}
    assert got["p1"] == ("CHEAP", "price") and got["p3"] == ("DEAR", "price")
    assert got["p2"][1] == "brand_price" and got["p2"][0] in ("CHEAP", "DEAR")  # cùng brand, dù MID gần giá hơn
    assert set(got) == {"p1", "p2", "p3"}  # không có danh mục tương ứng thì bỏ, không ép

    events = build_events(raw, mapped).cache()
    assert events.count() == 3 and events.select("event_id").distinct().count() == 3
    assert funnel(events) == {"sessions": 1, "view_rate": 1, "cart_rate": 0, "purchase_rate": 1}
    [s] = build_sessions(events).collect()
    assert (s["views"], s["purchases"], s["products"]) == (2, 1, len({got[p][0] for p in got}))
    [replay] = replay_sessions(events, 10)
    assert [(kind, seconds) for kind, _, seconds in replay["steps"]] == [("view", 0), ("view", 1), ("purchase", 59)]


def test_rerun_replaces_only_rees46(iceberg_spark):
    spark = iceberg_spark
    spark.sql("CREATE NAMESPACE IF NOT EXISTS local.rees46")

    def frame(source, n):
        return spark.range(n).selectExpr("id", f"'{source}' AS source", "timestamp'2019-11-01' + make_interval(0,0,0,cast(id as int)) AS at")

    save(spark, frame("rees46_backfill", 3), "local.rees46.events", day="at")
    frame("live", 2).writeTo("local.rees46.events").append()
    save(spark, frame("rees46_backfill", 5), "local.rees46.events", day="at")
    assert {r["source"]: r["count"] for r in spark.table("local.rees46.events").groupBy("source").count().collect()} == {
        "rees46_backfill": 5, "live": 2}
    for _ in range(2):  # bảng không có cột source: thay cả bảng
        save(spark, spark.range(4), "local.rees46.product_map")
    assert spark.table("local.rees46.product_map").count() == 4


def test_sample_keeps_whole_users(tmp_path):
    rows = [sample.HEADER] + [f'2019-11-01 00:00:00 UTC,view,1,2,,"a, b",1.50,{u},s{u}'.encode() for u in range(1000)] * 2
    packed = gzip.compress(b"\n".join(rows))
    stats = {"read": 0, "kept": 0, "bad": 0}
    blocks = (packed[i:i + 100] for i in range(0, len(packed), 100))
    kept = list(sample.select(sample.gunzip_lines(blocks), 10, "salt", stats))
    users = [r[6] for r in kept]
    assert stats["read"] == 2000 and 100 < len(kept) < 300 and all(users.count(u) == 2 for u in users)
    assert kept[0][5] == 150 and kept[0][4] == "a, b" and kept[0][6].startswith("usr_rs_")
    with pytest.raises(ValueError):
        list(sample.select(iter([b"other,header"]), 10, "salt", stats))
