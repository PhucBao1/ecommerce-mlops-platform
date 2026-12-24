"""Event → bảng của recsys_db (design doc recsys-v2 4.2)."""

from datetime import datetime, timedelta, timezone

from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from recommendation.db import db
from recommendation.models import Activity, Item, Stock
from recommendation.settings import get_settings

GROUP = "recommendation"


def _upsert_newer(session: Session, table: type, key: str, row: dict) -> None:
    """Event cũ tới muộn không ghi đè bản mới."""
    stmt = insert(table).values(row)
    session.execute(stmt.on_conflict_do_update(
        index_elements=[key], set_={k: stmt.excluded[k] for k in row if k != key},
        where=table.version < stmt.excluded.version))


@handler("catalog.product.upserted.v1", group=GROUP)
def on_product(envelope: Envelope, session: Session) -> None:
    p = envelope.payload
    _upsert_newer(session, Item, "product_id", {k: p[k] for k in ("product_id", "variant_id", "title", "status", "version")})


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


@handler("review.review.submitted.v1", group=GROUP)
def on_reviewed(envelope: Envelope, session: Session) -> None:
    """Chấm 1–2 sao: không gợi ý lại, và không dùng làm gu của người này."""
    if envelope.user_id:
        touch(session, f"u:{envelope.user_id}", envelope.payload["product_id"], envelope.occurred_at,
              disliked=envelope.payload["rating"] <= 2)


def forget_old_activity() -> int:
    limit = datetime.now(timezone.utc) - timedelta(days=get_settings().activity_retention_days)
    with db.factory() as session, session.begin():
        return session.execute(delete(Activity).where(Activity.last_at < limit)).rowcount


JOBS = {"forget-old-activity": (3600.0, forget_old_activity)}
