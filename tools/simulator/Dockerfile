FROM python:3.10-slim

ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PATH=/opt/venv/bin:$PATH PYTHONPATH=/app/src
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.1,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=/build/pyproject.toml \
    --mount=type=bind,source=uv.lock,target=/build/uv.lock \
    --mount=type=bind,source=packages,target=/build/packages,rw \
    --mount=type=bind,source=tools/simulator/pyproject.toml,target=/build/tools/simulator/pyproject.toml \
    cd /build && uv sync --frozen --package simulator --no-dev --no-editable
WORKDIR /app
COPY tools/simulator/src /app/src
COPY configs/search /app/configs/search
RUN useradd --create-home --uid 10001 app
USER app
ENTRYPOINT ["python", "-m", "simulator"]
