"""Cập nhật chỉ mục từ event của catalog và cart-order (design doc search 4.1)."""

from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from search.embedding import MODEL_ID, get_embedder
from search.models import SearchDocument, VariantStock

GROUP = "search-index"
MAX_ATTRS_CHARS = 4000


def passage(payload: dict) -> str:
    """Văn bản đưa vào embedding: tiêu đề và danh mục trước, vì model chỉ đọc 128 token đầu."""
    return ". ".join([payload["title"], " ".join(payload["category_path"]), *payload["features"][:3]])


def index_product(payload: dict, session: Session) -> None:
    current = session.scalar(select(SearchDocument.version).where(SearchDocument.product_id == payload["product_id"]))
    if current is not None and current >= payload["version"]:
        return  # event cũ tới muộn
    available = session.scalar(select(VariantStock.available).where(VariantStock.variant_id == payload["variant_id"]))
    attrs = " ".join([*payload["features"], *(f"{k} {v}" for k, v in payload["attributes"].items())])
    row = {
        "product_id": payload["product_id"], "variant_id": payload["variant_id"], "title": payload["title"],
        "brand": payload["brand"], "category_ids": payload["category_ids"],
        "category_path": " > ".join(payload["category_path"]), "attrs_text": attrs[:MAX_ATTRS_CHARS],
        "price_cents": payload["price_cents"], "thumbnail_url": payload["thumbnail_url"],
        "rating_avg": payload["rating_avg"], "rating_count": payload["rating_count"],
        "in_stock": available is None or available > 0, "status": payload["status"],
        "version": payload["version"], "embedding": get_embedder().passages([passage(payload)])[0],
        "embedding_model": MODEL_ID,
    }
    stmt = insert(SearchDocument).values(row)
    session.execute(stmt.on_conflict_do_update(
        index_elements=["product_id"], set_={k: stmt.excluded[k] for k in row if k != "product_id"},
        where=SearchDocument.version < stmt.excluded.version))


def update_stock(payload: dict, session: Session) -> None:
    """`version` tăng theo từng biến thể ở cart-order: event tới sai thứ tự không ghi đè số mới."""
    stmt = insert(VariantStock).values(variant_id=payload["variant_id"], available=payload["available"],
                                       version=payload["stock_version"])
    changed = session.scalar(stmt.on_conflict_do_update(
        index_elements=["variant_id"],
        set_={"available": stmt.excluded.available, "version": stmt.excluded.version},
        where=VariantStock.version < stmt.excluded.version).returning(VariantStock.variant_id))
    if changed is not None:
        session.execute(update(SearchDocument).where(SearchDocument.variant_id == payload["variant_id"])
                        .values(in_stock=payload["available"] > 0))


@handler("catalog.product.upserted.v1", group=GROUP)
def on_product(envelope: Envelope, session: Session) -> None:
    index_product(envelope.payload, session)


@handler("inventory.stock.adjusted.v1", group=GROUP)
def on_adjusted(envelope: Envelope, session: Session) -> None:
    update_stock(envelope.payload, session)


@handler("inventory.stock.reserved.v1", group=GROUP)
def on_reserved(envelope: Envelope, session: Session) -> None:
    update_stock(envelope.payload, session)


@handler("inventory.stock.released.v1", group=GROUP)
def on_released(envelope: Envelope, session: Session) -> None:
    update_stock(envelope.payload, session)

