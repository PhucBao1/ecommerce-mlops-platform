"""recommendation — gợi ý sản phẩm. Design doc: docs/design/recsys-v2.md."""

from ecom_common.service import create_app

from recommendation.db import db
from recommendation.engine import get_engine
from recommendation.routes import router

app = create_app("recommendation", ready={"database": db.ping, "model": get_engine})
app.include_router(router)
