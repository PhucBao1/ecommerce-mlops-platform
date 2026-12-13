FROM python:3.10-slim

# Cài đặt các công cụ cơ bản. gettext-base (envsubst) — dùng để sinh
# feature_store.yaml thật từ REDIS_PASSWORD env var lúc container start (xem CMD),
# tránh hardcode password (bug thật: hardcode "123" gây Feast auth fail trên AWS
# vì Redis thật dùng password khác).
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gettext-base \
    && rm -rf /var/lib/apt/lists/*

# WORKDIR
WORKDIR /app


# Copy file requirements và cài đặt
COPY services/stream_consumer/src/stream_consumer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY packages/ecom_common /tmp/ecom_common
RUN pip install --no-cache-dir --no-deps /tmp/ecom_common

# =========================================================
# COPY PROJECT
# =========================================================
COPY artifacts/nlp_models /app/artifacts/nlp_models

# Copy source code + feature repo Feast (code mở bằng đường dẫn tương đối, cwd /app)
COPY services/stream_consumer/src /app/src
COPY ml/feature_store/feature_repo /app/ml/feature_store/feature_repo

ENV PYTHONPATH=/app/src

#EXPOSE 8010

# Sinh feature_store.yaml thật từ template (envsubst REDIS_PASSWORD) trước khi chạy
CMD ["sh", "-c", "envsubst < /app/ml/feature_store/feature_repo/feature_store.yaml > /tmp/fs.yaml && mv /tmp/fs.yaml /app/ml/feature_store/feature_repo/feature_store.yaml && exec python -m stream_consumer.stream"]
