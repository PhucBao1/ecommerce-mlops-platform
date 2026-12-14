# File: docker/Dockerfile.api
FROM python:3.10-slim

# Cài đặt các công cụ cơ bản
#RUN apt-get update && apt-get install -y gcc g++ && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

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
    --mount=type=bind,source=services/nlp/pyproject.toml,target=/build/services/nlp/pyproject.toml \
    cd /build && uv sync --frozen --package nlp-api --no-dev --no-editable
WORKDIR /app

#4. Copy thư mục model đã train vào Docker
# Đường dẫn bên trái là ở máy bạn, bên phải là ở trong Docker
COPY ./artifacts/nlp_models/phobert/version_001 /app/artifacts/nlp_models/phobert/version_001

# Copy source code API vào container
COPY services/nlp/src/nlp_api/phobert_api.py /app/phobert_api.py

# 6. Set biến môi trường để code api.py biết đường dẫn model nằm ở đâu trong Docker
ENV MODEL_PATH="/app/artifacts/nlp_models/phobert/version_001"
ENV MODEL_VERSION="v1.0.0"

ENV HF_HOME="/app/model_cache"

RUN mkdir -p /app/model_cache \
    && useradd --no-create-home --system --uid 1001 app \
    && chown -R app:app /app
USER app

# Mở port 8000 để Spark có thể gọi vào
EXPOSE 8000

# Lệnh khởi động server khi container chạy
CMD ["uvicorn", "phobert_api:app", "--host", "0.0.0.0", "--port", "8000"]
