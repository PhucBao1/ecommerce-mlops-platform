"""enrichment — gợi ý thuộc tính sản phẩm. Design doc: docs/design/catalog-enrichment.md."""

from ecom_common.service import create_app

from enrichment.db import db
from enrichment.routes import router

app = create_app("enrichment", ready={"database": db.ping})
app.include_router(router)
