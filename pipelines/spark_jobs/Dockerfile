# Danh sách deps đã khóa của spark-jobs (uv.lock, REFACTOR_PLAN GĐ4). Image Spark giữ Python
# hệ thống (pyspark có sẵn trong base) nên xuất requirements rồi cài bằng pip, không dùng venv.
FROM python:3.10-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /bin/uv
WORKDIR /build
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY pipelines/spark_jobs/pyproject.toml pipelines/spark_jobs/
RUN uv export --frozen --package spark-jobs --no-dev --no-emit-workspace --no-hashes \
      --no-header -o /requirements.txt

FROM tabulario/spark-iceberg:latest

# Chuyển sang quyền root để có thể ghi file vào thư mục /opt/spark/jars
USER root

# Tải Hadoop AWS
RUN curl -o /opt/spark/jars/hadoop-aws-3.3.4.jar \
    https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar

# Tải AWS SDK Bundle
RUN curl -o /opt/spark/jars/aws-java-sdk-bundle-1.12.262.jar \
    https://repo1.maven.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar

# Tải thêm Iceberg AWS Bundle (Bắt buộc để dùng được org.apache.iceberg.aws.s3.S3FileIO)
RUN curl -o /opt/spark/jars/iceberg-aws-bundle-1.4.3.jar \
    https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-aws-bundle/1.4.3/iceberg-aws-bundle-1.4.3.jar

# Tải PostgreSQL JDBC Driver
RUN curl -o /opt/spark/jars/postgresql-42.5.4.jar \
    https://repo1.maven.org/maven2/org/postgresql/postgresql/42.5.4/postgresql-42.5.4.jar

# 👇 1. Ép Spark sử dụng đúng Python 3
ENV PYSPARK_PYTHON=python3
ENV PYSPARK_DRIVER_PYTHON=python3

# 👇 2. Cài đặt Python requirements bằng python3 -m pip (thay vì pip không)
COPY --from=deps /requirements.txt /tmp/requirements.txt
RUN python3 -m pip install --upgrade pip
# uv export không ghi index của torch bản CPU → khai báo lại cho pip
RUN python3 -m pip install --no-cache-dir -r /tmp/requirements.txt \
      --extra-index-url https://download.pytorch.org/whl/cpu

# =========================
# SPARK CONFIG (QUAN TRỌNG)
# =========================
#COPY pipelines/spark_jobs/conf/spark-defaults.conf /opt/spark/conf/spark-defaults.conf
#COPY pipelines/spark_jobs/conf/hive-site.xml /opt/spark/conf/hive-site.xml
#ENV SPARK_CONF_DIR=/opt/spark/conf
# Thư mục config Spark
ENV SPARK_CONF_DIR=/opt/spark/conf
COPY pipelines/spark_jobs/conf/spark-defaults.conf /opt/spark/conf/spark-defaults.conf

# 3. [QUAN TRỌNG] Đóng gói toàn bộ code vào trong Image
COPY pipelines/spark_jobs/src /opt/workspace/src
ENV PYTHONPATH=/opt/workspace/src
COPY ./artifacts/nlp_models /opt/workspace/artifacts/nlp_models

# Copy entrypoint của bạn
COPY pipelines/spark_jobs/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Đặt thư mục làm việc mặc định
WORKDIR /opt/workspace

# QUAN TRỌNG
ENTRYPOINT ["/entrypoint.sh"]
