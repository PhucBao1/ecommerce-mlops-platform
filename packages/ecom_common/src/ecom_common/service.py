"""Khung chung cho service FastAPI: log JSON, trace, /metrics, /health, /ready, lỗi problem+json.

    app = create_app("catalog", ready={"database": db.ping})
    app.include_router(router)
"""

import logging
from contextlib import asynccontextmanager
from typing import Callable, Mapping

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from ecom_common.logging import setup_json_logging
from ecom_common.problems import install_problem_handlers
from ecom_common.tracing import setup_tracing, shutdown_tracing

logger = logging.getLogger(__name__)


def create_app(
    name: str,
    *,
    ready: Mapping[str, Callable[[], object]] | None = None,
    on_startup: Callable[[], None] | None = None,
    on_shutdown: Callable[[], None] | None = None,
    version: str = "0.1.0",
) -> FastAPI:
    """`ready`: tên phụ thuộc → hàm kiểm (raise nếu chưa sẵn sàng); chạy ở `GET /ready`."""
    setup_json_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if on_startup:
            on_startup()
        logger.info("service_startup", extra={"service": name})
        yield
        if on_shutdown:
            on_shutdown()
        shutdown_tracing()

    app = FastAPI(title=name, version=version, lifespan=lifespan)
    install_problem_handlers(app)
    setup_tracing(name, app)
    Instrumentator(excluded_handlers=["/health", "/ready", "/metrics"]).instrument(app).expose(
        app, include_in_schema=False
    )
    app.state.ready_checks = dict(ready or {})

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    def ready_endpoint():
        for dependency, check in app.state.ready_checks.items():
            try:
                check()
            except Exception as exc:
                logger.warning("service_not_ready", extra={"dependency": dependency,
                                                          "error": type(exc).__name__})
                return JSONResponse({"status": "not_ready", "reason": dependency}, status_code=503)
        return {"status": "ready"}

    return app
