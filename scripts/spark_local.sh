#!/usr/bin/env bash
# Chạy một job Spark trên máy dev; bảng Iceberg nằm ở data/dev/warehouse (ADR-0016).
#   scripts/spark_local.sh land_events.py --bootstrap localhost:9092 …
set -euo pipefail
cd "$(dirname "$0")/.."
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-17-openjdk-amd64}"
jars="$HOME/.cache/ecom-jars"
maven=https://repo1.maven.org/maven2/org/apache
mkdir -p "$jars"
for path in \
  iceberg/iceberg-spark-runtime-3.4_2.12/1.4.3/iceberg-spark-runtime-3.4_2.12-1.4.3.jar \
  spark/spark-sql-kafka-0-10_2.12/3.4.4/spark-sql-kafka-0-10_2.12-3.4.4.jar \
  spark/spark-token-provider-kafka-0-10_2.12/3.4.4/spark-token-provider-kafka-0-10_2.12-3.4.4.jar \
  kafka/kafka-clients/3.3.2/kafka-clients-3.3.2.jar \
  commons/commons-pool2/2.11.1/commons-pool2-2.11.1.jar; do
  file="$jars/$(basename "$path")"
  if [ ! -s "$file" ]; then
    curl -fsSL --retry 3 -o "$file.part" "$maven/$path"
    mv "$file.part" "$file"
  fi
done
UV_PROJECT_ENVIRONMENT=.venvs/spark-jobs uv sync --frozen --package spark-jobs --quiet
job="$1"
shift
export PYTHONPATH=pipelines/spark_jobs/src PYSPARK_PYTHON=.venvs/spark-jobs/bin/python
exec .venvs/spark-jobs/bin/spark-submit --master 'local[6]' --driver-memory "${SPARK_MEMORY:-2g}" \
  --conf spark.sql.shuffle.partitions=24 --conf spark.ui.enabled=false \
  --jars "$(printf '%s,' "$jars"/*.jar)" "pipelines/spark_jobs/src/spark_jobs/jobs/$job" "$@"
