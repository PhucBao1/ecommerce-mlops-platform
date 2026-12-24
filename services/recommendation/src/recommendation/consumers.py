"""Event → bảng của recsys_db (design doc recsys-v2 4.2)."""

from datetime import datetime, timedelta, timezone

import numpy as np
from ecom_common.embedding import product_passage
from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from recommendation.db import db
from recommendation.embedding import get_embedder
from recommendation.engine import model_items
from recommendation.models import Activity, Item, Purchase, Stock
from recommendation.settings import get_settings

GROUP = "recommendation"
# Nhóm riêng: lần chạy đầu đọc lại cả các đơn còn trong Kafka
PURCHASE_GROUP = "recommendation-purchases"
EMBED_BATCH = 32


def _upsert_newer(session: Session, table: type, key: str, row: dict) -> None:
    """Event cũ tới muộn không ghi đè bản mới."""
    stmt = insert(table).values(row)
    session.execute(stmt.on_conflict_do_update(
        index_elements=[key], set_={k: stmt.excluded[k] for k in row if k != key},
        where=table.version < stmt.excluded.version))


@handler("catalog.product.upserted.v1", group=GROUP)
def on_product(envelope: Envelope, session: Session) -> None:
    p = envelope.payload
    row = {k: p[k] for k in ("product_id", "variant_id", "title", "status", "version", "category_path")}
    stmt = insert(Item).values(row | {"passage": product_passage(p)})
    # Nội dung đổi thì vector cũ hết đúng: xóa để `embed_new_items` tính lại
    same = Item.passage == stmt.excluded.passage
    session.execute(stmt.on_conflict_do_update(
        index_elements=["product_id"], where=Item.version < stmt.excluded.version,
        set_={k: stmt.excluded[k] for k in (*row, "passage") if k != "product_id"}
        | {"embedding": case((same, Item.embedding)), "embedded_at": case((same, Item.embedded_at))}))


def embed_new_items() -> int:
    """Tính vector cho sản phẩm không có trong mô hình. Tách khỏi consumer để model lỗi không đẩy event vào DLQ."""
    with db.factory() as session:
        waiting = session.scalars(select(Item.product_id).where(
            Item.embedding.is_(None), Item.passage.is_not(None), Item.status == "ACTIVE")).all()
    waiting = [p for p in waiting if p not in model_items()]
    for start in range(0, len(waiting), EMBED_BATCH):
        with db.factory() as session, session.begin():
            rows = session.execute(select(Item.product_id, Item.passage).where(
                Item.product_id.in_(waiting[start:start + EMBED_BATCH]))).all()
            vectors = get_embedder().passages([r.passage for r in rows]).astype(np.float32)
            for row, vector in zip(rows, vectors):
                # So lại passage: sản phẩm có thể vừa được sửa trong lúc tính
                session.execute(update(Item).where(Item.product_id == row.product_id, Item.passage == row.passage)
                                .values(embedding=vector.tobytes(), embedded_at=datetime.now(timezone.utc)))
    return len(waiting)


def _on_stock(envelope: Envelope, session: Session) -> None:
    p = envelope.payload
    _upsert_newer(session, Stock, "variant_id",
                  {"variant_id": p["variant_id"], "available": p["available"], "version": p["stock_version"]})


# `committed` không đổi số còn bán được (đã trừ lúc `reserved`)
for _topic in ("adjusted", "reserved", "released"):
    handler(f"inventory.stock.{_topic}.v1", group=GROUP)(_on_stock)


def touch(session: Session, subject: str, product_id: str, at: datetime, **flags: bool) -> None:
    stmt = insert(Activity).values(subject=subject, product_id=product_id, last_at=at, **flags)
    session.execute(stmt.on_conflict_do_update(
        index_elements=["subject", "product_id"], set_={"last_at": stmt.excluded.last_at, **flags},
        where=Activity.last_at <= stmt.excluded.last_at))


def _subject(envelope: Envelope) -> str:
    return f"u:{envelope.user_id}" if envelope.user_id else f"s:{envelope.session_id}"


@handler("track.product.viewed.v1", group=GROUP)
def on_viewed(envelope: Envelope, session: Session) -> None:
    touch(session, _subject(envelope), envelope.payload["product_id"], envelope.occurred_at)


@handler("track.cart_item.added.v1", group=GROUP)
def on_added(envelope: Envelope, session: Session) -> None:
    product_id = session.scalar(select(Item.product_id).where(Item.variant_id == envelope.payload["variant_id"]))
    if product_id:
        touch(session, _subject(envelope), product_id, envelope.occurred_at)


@handler("order.order.confirmed.v1", group=GROUP)
def on_confirmed(envelope: Envelope, session: Session) -> None:
    for item in envelope.payload["items"]:
        touch(session, f"u:{envelope.user_id}", item["product_id"], envelope.occurred_at, purchased=True)


@handler("order.order.cancelled.v1", group=GROUP)
def on_cancelled(envelope: Envelope, session: Session) -> None:
    for item in envelope.payload["items"]:
        session.execute(update(Activity).values(purchased=False).where(
            Activity.subject == f"u:{envelope.user_id}", Activity.product_id == item["product_id"]))


def _purchase(envelope: Envelope, session: Session, *, cancelled: bool) -> None:
    """Hai topic đọc song song nên event hủy có thể tới trước: đã hủy thì không quay lại thành đã mua."""
    p = envelope.payload
    for product_id in {i["product_id"] for i in p["items"]}:
        stmt = insert(Purchase).values(order_id=p["order_id"], product_id=product_id, user_id=envelope.user_id,
                                       cancelled=cancelled, purchased_at=envelope.occurred_at)
        key = ["order_id", "product_id"]
        session.execute(stmt.on_conflict_do_update(index_elements=key, set_={"cancelled": True}) if cancelled
                        else stmt.on_conflict_do_nothing(index_elements=key))


@handler("order.order.confirmed.v1", group=PURCHASE_GROUP)
def on_purchase(envelope: Envelope, session: Session) -> None:
    _purchase(envelope, session, cancelled=False)


@handler("order.order.cancelled.v1", group=PURCHASE_GROUP)
def on_purchase_cancelled(envelope: Envelope, session: Session) -> None:
    _purchase(envelope, session, cancelled=True)


@handler("review.review.submitted.v1", group=GROUP)
def on_reviewed(envelope: Envelope, session: Session) -> None:
    """Chấm 1–2 sao: không gợi ý lại, và không dùng làm gu của người này."""
    if envelope.user_id:
        touch(session, f"u:{envelope.user_id}", envelope.payload["product_id"], envelope.occurred_at,
              disliked=envelope.payload["rating"] <= 2)


def forget_old_activity() -> int:
    limit = datetime.now(timezone.utc) - timedelta(days=get_settings().activity_retention_days)
    with db.factory() as session, session.begin():
        session.execute(delete(Purchase).where(Purchase.purchased_at < limit))
        return session.execute(delete(Activity).where(Activity.last_at < limit)).rowcount


JOBS = {"forget-old-activity": (3600.0, forget_old_activity), "embed-new-items": (10.0, embed_new_items)}
