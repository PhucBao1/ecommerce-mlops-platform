"""Service identity — hồ sơ người dùng (lát 0), ủy quyền cho agent (lát 2).

Design doc: docs/design/identity-and-auth.md mục 4.4.
"""

import logging
from contextlib import asynccontextmanager

from ecom_common.auth import install_auth_error_handler
from ecom_common.logging import setup_json_logging
from ecom_common.tracing import setup_tracing, shutdown_tracing
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.orm import Session

from identity.db import get_session
from identity.users import router as users_router

setup_json_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("identity_startup")
    yield
    shutdown_tracing()


app = FastAPI(title="identity", version="0.1.0", lifespan=lifespan)
install_auth_error_handler(app)
app.include_router(users_router)
setup_tracing("identity", app)
Instrumentator(excluded_handlers=["/health", "/ready", "/metrics"]).instrument(app).expose(
    app, include_in_schema=False
)


@app.get("/health", include_in_schema=False)
def health():
    """Liveness: process còn sống, không kiểm phụ thuộc."""
    return {"status": "ok"}


@app.get("/ready", include_in_schema=False)
def ready(session: Session = Depends(get_session)):
    """Readiness: kết nối được identity_db và schema đã migrate."""
    try:
        session.execute(text("SELECT 1 FROM users LIMIT 1"))
    except Exception as exc:
        logger.warning("identity_not_ready", extra={"error": type(exc).__name__})
        return JSONResponse({"status": "not_ready", "reason": "database"}, status_code=503)
    return {"status": "ready"}
