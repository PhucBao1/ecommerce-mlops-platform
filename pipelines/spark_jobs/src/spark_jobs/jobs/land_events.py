"""Job `land_events`: event từ Kafka → `bronze.events` (tracking-and-experiment 4.1).

    spark-submit land_events.py --bootstrap localhost:9092 --registry http://localhost:8081 \\
        --warehouse data/dev/warehouse --checkpoint data/dev/checkpoints/land_events

Đọc hết phần mới rồi dừng (availableNow), nên lên lịch chạy định kỳ được. Checkpoint giữ offset; Iceberg
commit theo epoch nên chạy lại không nhân đôi. Outbox là at-least-once: job sau vẫn khử trùng theo `event_id`.
"""

import argparse
import json
import logging

import requests
from pyspark.sql import functions as F
from pyspark.sql.types import BooleanType, StringType, StructField, StructType, TimestampType

from spark_jobs.spark.session import create_local_session, create_spark_session

TOPICS = r"(track|search|recsys|experiment|order)\.[a-z_]+\.[a-z_]+\.v[0-9]+"  # không khớp *.dlq
TABLE = "lakehouse.bronze.events"
FIELDS = ("event_id", "event_type", "user_id", "session_id", "anonymous_id")
ENVELOPE = StructType([*(StructField(f, StringType()) for f in FIELDS), StructField("occurred_at", TimestampType()),
                       StructField("simulated", BooleanType()), StructField("payload", StringType())])


def schema_lookup(registry_url: str):
    """id → schema lúc ghi, nhớ trong từng task. Không dùng lru_cache: Spark không pickle được nó từ `__main__`."""
    known: dict[int, dict] = {}

    def lookup(schema_id: int) -> dict:
        if schema_id not in known:
            response = requests.get(f"{registry_url}/schemas/ids/{schema_id}", timeout=10)
            response.raise_for_status()
            known[schema_id] = json.loads(response.json()["schema"])
        return known[schema_id]

    return lookup


def decode(topic: str, value: bytes, writer_schema) -> tuple:
    """Message Confluent → các cột của ENVELOPE. `writer_schema(id)` trả schema lúc ghi."""
    from ecom_events import registry
    from ecom_events.producer import unframe

    schema_id, data = unframe(value)
    event = registry.decode(topic, data, writer_schema(schema_id))
    return (*(event[f] for f in FIELDS), event["occurred_at"], event["simulated"],
            json.dumps(event["payload"], ensure_ascii=False, default=str))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bootstrap", required=True)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--warehouse", help="thư mục Iceberg trên máy dev; bỏ trống thì dùng catalog JDBC")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    spark = create_local_session("land_events", args.warehouse) if args.warehouse else create_spark_session()
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lakehouse.bronze")
    spark.sql(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
        topic string, kafka_partition int, kafka_offset bigint, event_id string, event_type string, user_id string,
        session_id string, anonymous_id string, occurred_at timestamp, simulated boolean, payload string)
        USING iceberg PARTITIONED BY (days(occurred_at)) TBLPROPERTIES ('format-version'='2')""")
    before = spark.table(TABLE).count()
    writer_schema = schema_lookup(args.registry)
    to_event = F.udf(lambda topic, value: decode(topic, bytes(value), writer_schema), ENVELOPE)
    messages = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", args.bootstrap)
                .option("subscribePattern", TOPICS).option("startingOffsets", "earliest")
                .option("maxOffsetsPerTrigger", 200_000).load())
    rows = messages.select("topic", F.col("partition").alias("kafka_partition"), F.col("offset").alias("kafka_offset"),
                           to_event("topic", "value").alias("e")).select("topic", "kafka_partition", "kafka_offset", "e.*")
    query = (rows.writeStream.format("iceberg").outputMode("append").trigger(availableNow=True)
             .option("checkpointLocation", args.checkpoint).option("fanout-enabled", "true").toTable(TABLE))
    query.awaitTermination()
    print({"added": spark.table(TABLE).count() - before})
    spark.table(TABLE).groupBy("event_type", "simulated").count().orderBy("event_type").show(50, truncate=False)
    spark.stop()


if __name__ == "__main__":
    main()
