FROM python:3.10-slim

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
    --mount=type=bind,source=services/recommendation/pyproject.toml,target=/build/services/recommendation/pyproject.toml \
    cd /build && uv sync --frozen --package recommendation --no-dev --no-editable
WORKDIR /app

COPY services/recommendation/src /app/src
COPY services/recommendation/alembic.ini /app/alembic.ini
COPY services/recommendation/migrations /app/migrations
COPY configs/experiments /app/configs/experiments

# Model embedding (MIT), ghim theo commit và sha256; không phụ thuộc mạng lúc chạy.
# mkdir trước: ADD --chmod=644 tự tạo thư mục thì thư mục cũng 644, user app không vào được
RUN mkdir -p /app/embedding
ADD --checksum=sha256:dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88 --chmod=644 \
    https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx/model_qint8_avx512_vnni.onnx /app/embedding/
ADD --checksum=sha256:0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39 --chmod=644 \
    https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx/tokenizer.json /app/embedding/
ENV EMBEDDING_MODEL_DIR=/app/embedding

ENV PYTHONPATH=/app/src
# Phép nhân ở đây nhỏ và mỗi request một luồng: để BLAS tự chia luồng thì các request giành nhau CPU
ENV OPENBLAS_NUM_THREADS=1
RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

# Migration chạy riêng: `alembic upgrade head` (container recommendation-migrate)
CMD ["uvicorn", "recommendation.main:app", "--host", "0.0.0.0", "--port", "8000"]
