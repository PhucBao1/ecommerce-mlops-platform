from datetime import datetime

import pytest
from spark_jobs.jobs.build_interactions import build, check

COLUMNS = ["user_id", "parent_asin", "rating", "ts", "verified_purchase"]


def rows(spark, *values):
    return spark.createDataFrame([(u, p, r, datetime(2022, 1, d), True) for u, p, r, d in values], COLUMNS)


def test_keeps_latest_rating_and_known_products(spark):
    catalog = spark.createDataFrame([("B01",), ("B02",)], ["parent_asin"])
    fact = build(rows(spark, ("u1", "B01", 5, 1), ("u1", "B01", 2, 9), ("u1", "B02", 4, 3),
                      ("u2", "B99", 5, 1), ("u2", "B01", 0, 1)), catalog)
    got = {(r.user_id, r.product_id): r.rating for r in fact.collect()}
    assert got == {("u1", "prd_b01"): 2, ("u1", "prd_b02"): 4}
    assert check(fact, 2)["rows"] == 2


def test_stops_on_missing_products(spark):
    catalog = spark.createDataFrame([("B01",), ("B02",)], ["parent_asin"])
    with pytest.raises(ValueError, match="1/2"):
        check(build(rows(spark, ("u1", "B01", 5, 1)), catalog), 2)
    with pytest.raises(ValueError, match="Không còn"):
        check(build(rows(spark, ("u1", "B99", 5, 1)), catalog), 2)
