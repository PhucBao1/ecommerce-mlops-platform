"""review — đánh giá sản phẩm. Design doc: docs/design/review.md."""

from ecom_common.service import create_app

from review.db import db
from review.routes import router

app = create_app("review", ready={"database": db.ping})
app.include_router(router)
