FROM python:3.10-slim

WORKDIR /app

COPY services/identity/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY packages/ecom_common /tmp/ecom_common
RUN pip install --no-cache-dir --no-deps /tmp/ecom_common

COPY services/identity/src /app/src
COPY services/identity/alembic.ini /app/alembic.ini
COPY services/identity/migrations /app/migrations

ENV PYTHONPATH=/app/src
RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

# Migration chạy riêng: `alembic upgrade head` (container identity-migrate)
CMD ["uvicorn", "identity.main:app", "--host", "0.0.0.0", "--port", "8000"]
