FROM python:3.10-slim

WORKDIR /app

# Deps từ uv.lock (REFACTOR_PLAN GĐ4) — uv và file cấu hình chỉ mount lúc cài, không nằm lại trong image
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PATH=/opt/venv/bin:$PATH
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.1,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=/build/pyproject.toml \
    --mount=type=bind,source=uv.lock,target=/build/uv.lock \
    --mount=type=bind,source=packages,target=/build/packages,rw \
    --mount=type=bind,source=services/tracking_ingest/pyproject.toml,target=/build/services/tracking_ingest/pyproject.toml \
    cd /build && uv sync --frozen --package tracking-ingest --no-dev --no-editable
WORKDIR /app

COPY services/tracking_ingest/src /app/src
# Cấu hình thí nghiệm nằm trong image (đổi thí nghiệm = deploy lại); compose dev mount đè để sửa nhanh
COPY configs/experiments /app/configs/experiments

ENV PYTHONPATH=/app/src
RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

CMD ["uvicorn", "tracking_ingest.main:app", "--host", "0.0.0.0", "--port", "8000"]
