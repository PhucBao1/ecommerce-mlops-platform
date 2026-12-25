"""Event → thông báo (design doc notification 4.2). `processed_events` và UNIQUE(source_event_id) chặn trùng."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from prometheus_client import Counter, Histogram
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from notification.content import KINDS, action_text, order_text, return_text
from notification.models import EmailDelivery, Notification, Preference
from notification.settings import get_settings

logger = logging.getLogger(__name__)
GROUP = "notification"
CHANNEL = "notifications"  # kênh LISTEN/NOTIFY từ worker sang API
CREATED = Counter("notifications_created_total", "Thông báo đã tạo", ["type"])
DELAY = Histogram("notification_delay_seconds", "Từ lúc event xảy ra tới lúc có thông báo", ["type"],
                  buckets=(0.5, 1, 2, 5, 10, 30, 60, 300, 3600))


def notify(session: Session, event: Envelope, kind: str, title: str, body: str, link: str, order_id: str | None = None) -> None:
    now = datetime.now(timezone.utc)
    if event.simulated or not event.user_id or now - event.occurred_at > timedelta(hours=get_settings().max_event_age_hours):
        return
    spec = KINDS[kind]
    off = set(session.scalars(select(Preference.channel).where(
        Preference.user_id == event.user_id, Preference.type == kind, Preference.enabled.is_(False)))) & set(spec.optional)
    channels = [c for c in spec.channels if c not in off]
    if not channels:
        return
    row = Notification(id=f"ntf_{uuid.uuid4().hex}", user_id=event.user_id, type=kind, title=title, body=body, link=link,
                       order_id=order_id, in_app="app" in channels, source_event_id=event.event_id)
    session.add(row)
    session.flush()
    if "email" in channels:
        session.add(EmailDelivery(notification_id=row.id))
    # Gửi đi khi transaction commit, nên API không bao giờ báo thông báo chưa có
    session.execute(select(func.pg_notify(CHANNEL, event.user_id)))
    CREATED.labels(kind).inc()
    DELAY.labels(kind).observe(max((now - event.occurred_at).total_seconds(), 0))


def _on_order(event: Envelope, session: Session, kind: str) -> None:
    if kind == "ORDER_CONFIRMED" and event.actor.type == "agent":
        # Lấy từ event của đơn, không phải của agent: phát cùng transaction với đơn nên agent chết vẫn báo được
        kind = "AGENT_ORDER_PLACED"
    order_id = event.payload["order_id"]
    notify(session, event, kind, *order_text(kind, event.payload), f"/orders/{order_id}", order_id)


for _name, _kind in {"confirmed": "ORDER_CONFIRMED", "cancelled": "ORDER_CANCELLED", "rejected": "ORDER_REJECTED",
                     "shipped": "ORDER_SHIPPED", "delivered": "ORDER_DELIVERED"}.items():
    handler(f"order.order.{_name}.v1", GROUP)(lambda event, session, kind=_kind: _on_order(event, session, kind))


def _on_return(event: Envelope, session: Session, kind: str) -> None:
    order_id = event.payload["order_id"]
    notify(session, event, kind, *return_text(kind, event.payload), f"/orders/{order_id}#returns", order_id)


for _name, _kind in {"approved": "RETURN_APPROVED", "rejected": "RETURN_REJECTED", "refunded": "RETURN_REFUNDED"}.items():
    handler(f"order.return.{_name}.v1", GROUP)(lambda event, session, kind=_kind: _on_return(event, session, kind))


@handler("agent.action.proposed.v1", GROUP)
def on_action_proposed(event: Envelope, session: Session) -> None:
    """US-2.8: chỉ nhắc khi khách đã rời khung chat."""
    if not event.payload["user_connected"]:
        notify(session, event, "ACTION_PENDING", *action_text(event.payload["tool"]),
               f"/?assistant={event.payload['conversation_id']}")
