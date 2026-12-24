"""Review mới → điểm sao của sản phẩm (US-1.12 AC1)."""

import logging

from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from catalog import cache
from catalog.events import product_upserted
from catalog.models import Category, Product

logger = logging.getLogger(__name__)


@handler("review.review.submitted.v1", group="catalog-ratings")
def on_review(envelope: Envelope, session: Session) -> None:
    product_id = envelope.payload["product_id"]
    product = session.scalar(select(Product).where(Product.id == product_id).with_for_update())
    if product is None:
        logger.warning("rating_unknown_product", extra={"product_id": product_id})
        return
    product.rating_sum += envelope.payload["rating"]
    product.rating_count += 1
    product.rating_avg = round(product.rating_sum / product.rating_count, 2)
    product.version += 1
    product.updated_at = func.now()
    names = dict(session.execute(select(Category.id, Category.name)
                                 .where(Category.id.in_(product.category.path.split("/")))).all())
    session.flush()
    session.refresh(product)
    product_upserted(session, product, [names[i] for i in product.category.path.split("/")])
    event.listen(session, "after_commit", lambda _: cache.drop([product_id]), once=True)
