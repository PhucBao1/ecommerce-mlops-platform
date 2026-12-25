"""`catalog.product.upserted.v1`: bản chụp đủ để consumer không phải gọi lại (design doc 4.4)."""

from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from sqlalchemy import select
from sqlalchemy.orm import Session

from catalog.models import Category, Product

TOPIC = "catalog.product.upserted.v1"
SYSTEM = Actor(type="system", id="catalog")


def category_names(session: Session, product: Product) -> list[str]:
    """Tên danh mục từ gốc tới lá."""
    ids = product.category.path.split("/")
    names = dict(session.execute(select(Category.id, Category.name).where(Category.id.in_(ids))).all())
    return [names[i] for i in ids]


def product_upserted(session: Session, product: Product, names: list[str], actor: Actor = SYSTEM) -> None:
    variant = product.default_variant
    payload = {
        "product_id": product.id,
        "variant_id": variant.id,
        "source_id": product.source_id,
        "title": product.title,
        "brand": product.brand,
        "category_id": product.category_id,
        "category_ids": product.category.path.split("/"),
        "category_path": names,
        "features": product.features,
        "attributes": {a.key: a.value for a in product.attributes},
        "price_cents": variant.price_cents,
        "currency": "USD",
        "thumbnail_url": product.images[0].url if product.images else None,
        "rating_avg": float(product.rating_avg),
        "rating_count": product.rating_count,
        "status": product.status,
        "version": product.version,
        "seller_id": product.seller_id,
        "description": product.description,
    }
    add_event(session, build_envelope(TOPIC, payload, producer="catalog", actor=actor), key=product.id)
