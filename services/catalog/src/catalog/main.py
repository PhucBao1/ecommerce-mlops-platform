"""Service catalog — nguồn sự thật về sản phẩm, giá, danh mục. Design doc: docs/design/catalog.md."""

from ecom_common.service import create_app

from catalog.db import db
from catalog.routes import router

app = create_app("catalog", ready={"database": db.ping})
app.include_router(router)
