"""tracking-ingest — event hành vi từ giao diện vào Kafka (lát 0 tối thiểu, đủ ở lát 1).

Design doc: docs/design/tracking-and-experiment.md mục 4.1.
"""

import logging
from contextlib import asynccontextmanager

from ecom_common.auth import install_auth_error_handler
from ecom_common.logging import setup_json_logging
from ecom_common.tracing import setup_tracing, shutdown_tracing
from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from tracking_ingest.ingest import _experiments, router
from tracking_ingest.settings import get_settings

setup_json_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Cấu hình thí nghiệm sai thì không khởi động (tốt hơn gán nhóm sai âm thầm)
    exps = _experiments(get_settings().experiments_dir)
    logger.info("tracking_ingest_startup", extra={"experiments": [e.id for e in exps]})
    yield
    producer = getattr(app.state, "producer", None)
    if producer is not None:
        producer.producer.flush(5)
    shutdown_tracing()


app = FastAPI(title="tracking-ingest", version="0.1.0", lifespan=lifespan)
install_auth_error_handler(app)
app.include_router(router)
setup_tracing("tracking-ingest", app)
Instrumentator(excluded_handlers=["/health", "/ready", "/metrics"]).instrument(app).expose(
    app, include_in_schema=False
)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/ready", include_in_schema=False)
def ready():
    """Sẵn sàng khi đọc được cấu hình thí nghiệm; Kafka lỗi lộ ra ở POST (500) và metric."""
    _experiments(get_settings().experiments_dir)
    return {"status": "ready"}
