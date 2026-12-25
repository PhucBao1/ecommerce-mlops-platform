"""Phát lại `catalog.product.upserted.v1` cho mọi sản phẩm, để service mới dựng bản chụp của nó.

    python -m catalog.republish

`version` giữ nguyên nên consumer đã có dữ liệu bỏ qua. Chạy lại được.
"""

from ecom_common.logging import setup_json_logging
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from catalog.db import db
from catalog.events import category_names, product_upserted
from catalog.models import Product

BATCH = 200


def republish() -> int:
    after, total = "", 0
    while True:
        with db.factory() as session, session.begin():
            page = session.scalars(select(Product).where(Product.id > after).order_by(Product.id).limit(BATCH).options(
                selectinload(Product.variants), selectinload(Product.attributes), selectinload(Product.images))).all()
            for product in page:
                product_upserted(session, product, category_names(session, product))
        if not page:
            return total
        after, total = page[-1].id, total + len(page)


if __name__ == "__main__":
    setup_json_logging()
    print({"republished": republish()})
