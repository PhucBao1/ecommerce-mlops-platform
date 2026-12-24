"""`catalog.product.upserted.v1`: bản chụp đủ để consumer không phải gọi lại (design doc 4.4)."""

from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from sqlalchemy.orm import Session

from catalog.models import Product

TOPIC = "catalog.product.upserted.v1"
SYSTEM = Actor(type="system", id="catalog")


def product_upserted(session: Session, product: Product, category_names: list[str]) -> None:
    variant = product.default_variant
    payload = {
        "product_id": product.id,
        "variant_id": variant.id,
        "source_id": product.source_id,
        "title": product.title,
        "brand": product.brand,
        "category_id": product.category_id,
        "category_ids": product.category.path.split("/"),
        "category_path": category_names,
        "features": product.features,
        "attributes": {a.key: a.value for a in product.attributes},
        "price_cents": variant.price_cents,
        "currency": "USD",
        "thumbnail_url": product.images[0].url if product.images else None,
        "rating_avg": float(product.rating_avg),
        "rating_count": product.rating_count,
        "status": product.status,
        "version": product.version,
    }
    add_event(session, build_envelope(TOPIC, payload, producer="catalog", actor=SYSTEM), key=product.id)
