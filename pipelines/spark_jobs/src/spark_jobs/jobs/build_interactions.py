"""Job `build_interactions`: tương tác Amazon đã lọc → `gold.fct_user_item_interactions`.

    spark-submit build_interactions.py --interactions data/dev/interactions \\
        --catalog data/dev/catalog_subset.parquet --out data/dev/gold/fct_user_item_interactions

Mỗi cặp (người dùng, sản phẩm) còn một dòng: lần đánh giá mới nhất. Khóa sản phẩm đổi sang
`product_id` của catalog. Đường dẫn là tham số, nên chạy trên S3 chỉ cần đổi `s3a://…`
(ADR-0014). Ghi Parquet; đăng ký bảng Iceberg làm cùng backfill REES46 (data-foundation 4.6).
"""

import argparse
import logging

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

logger = logging.getLogger(__name__)


def build(interactions: DataFrame, catalog: DataFrame) -> DataFrame:
    products = catalog.select("parent_asin").distinct()
    latest = (
        interactions.where(F.col("rating").between(1, 5) & F.col("ts").isNotNull() & F.col("user_id").isNotNull())
        .join(F.broadcast(products), "parent_asin", "left_semi")
        .groupBy("user_id", "parent_asin")
        # max của struct so theo trường đầu trước: dòng có ts lớn nhất
        .agg(F.max(F.struct("ts", "rating", "verified_purchase")).alias("last"))
    )
    return latest.select(
        "user_id", F.concat(F.lit("prd_"), F.lower("parent_asin")).alias("product_id"),
        F.col("last.rating").cast("tinyint").alias("rating"), F.col("last.ts").alias("ts"),
        F.col("last.verified_purchase").alias("verified_purchase"))


def check(fact: DataFrame, n_products: int) -> dict:
    """Dữ liệu hỏng thì dừng trước khi model học trên đó."""
    row = fact.agg(F.count("*").alias("rows"), F.countDistinct("product_id").alias("products"),
                   F.min("ts").alias("first"), F.max("ts").alias("last")).first()
    if row["rows"] == 0:
        raise ValueError("Không còn tương tác nào sau khi lọc")
    if row["products"] < 0.95 * n_products:
        raise ValueError(f"Chỉ {row['products']}/{n_products} sản phẩm có tương tác")
    return {k: str(v) if k in ("first", "last") else v for k, v in row.asDict().items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--interactions", required=True)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--files", type=int, default=16)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    # Bộ nhớ, số partition: đặt bằng spark-submit --conf
    spark = SparkSession.builder.appName("build_interactions").getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    catalog = spark.read.parquet(args.catalog)
    fact = build(spark.read.option("pathGlobFilter", "*.parquet").parquet(args.interactions), catalog)
    fact.repartition(args.files, "user_id").sortWithinPartitions("user_id", "ts").write.mode("overwrite").parquet(args.out)
    print(check(spark.read.parquet(args.out), catalog.count()))
    spark.stop()


if __name__ == "__main__":
    main()
