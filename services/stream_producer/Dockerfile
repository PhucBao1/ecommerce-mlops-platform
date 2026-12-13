FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*


COPY services/stream_producer/src/stream_producer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY packages/ecom_common /tmp/ecom_common
RUN pip install --no-cache-dir --no-deps /tmp/ecom_common

COPY services/stream_producer/src/stream_producer /app/src/data_pipeline/streaming/producer

# Set PYTHONPATH để Python tìm 'src'
ENV PYTHONPATH=/app

EXPOSE 8002

CMD ["uvicorn", "stream_producer.main:app", "--host", "0.0.0.0", "--port", "8002"]
