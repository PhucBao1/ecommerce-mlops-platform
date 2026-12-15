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


# Deps từ uv.lock (REFACTOR_PLAN GĐ4). uv, pyproject gốc, lock, packages/ và pyproject của member
# chỉ mount lúc cài → không nằm lại trong image; lớp này build lại khi chúng đổi.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PATH=/opt/venv/bin:$PATH
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.1,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=/build/pyproject.toml \
    --mount=type=bind,source=uv.lock,target=/build/uv.lock \
    --mount=type=bind,source=packages,target=/build/packages,rw \
    --mount=type=bind,source=services/stream_consumer/pyproject.toml,target=/build/services/stream_consumer/pyproject.toml \
    cd /build && uv sync --frozen --package stream-consumer --no-dev --no-editable
WORKDIR /app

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
