"""Máy trạng thái đơn hàng (design doc 4.2). Mọi hàm nhận đơn **đã khóa** (`lock_order`)."""

import logging
from datetime import datetime, timezone

from ecom_common.auth import Principal
from ecom_events.envelope import SIMULATED_PREFIX, Actor, build_envelope
from ecom_events.outbox import add_event
from prometheus_client import Counter
from sqlalchemy import select
from sqlalchemy.orm import Session

from cart_order import coupons, stock
from cart_order.models import OPEN, Order, OrderStatusHistory, Shipment
from cart_order.money import line_cents

logger = logging.getLogger(__name__)
HOUSE = "house"  # hàng không có người bán: sàn tự bán
ORDERS = Counter("orders_total", "Đơn theo trạng thái đi qua", ["status", "reason", "simulated"])
TRANSITIONS = {
    "PENDING": {"REJECTED", "AWAITING_PAYMENT", "CONFIRMED", "CANCELLED"},
    "AWAITING_PAYMENT": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"SHIPPED", "CANCELLED"},
    "SHIPPED": {"DELIVERED"},
    "DELIVERED": {"COMPLETED"},
}
EVENTS = {"PENDING": "placed", "CONFIRMED": "confirmed", "CANCELLED": "cancelled", "REJECTED": "rejected",
          "SHIPPED": "shipped", "DELIVERED": "delivered", "COMPLETED": "completed"}


def actor_of(principal: Principal) -> Actor:
    return Actor(**principal.actor.model_dump())


def lock_order(session: Session, order_id: str) -> Order | None:
    return session.scalar(select(Order).where(Order.id == order_id).with_for_update()
                          .execution_options(populate_existing=True))


def record(session: Session, order: Order, actor: Actor, reason: str | None = None) -> None:
    """Ghi lịch sử và event cho trạng thái hiện tại của đơn."""
    session.add(OrderStatusHistory(order_id=order.id, status=order.status, reason=reason, actor=actor.model_dump()))
    ORDERS.labels(order.status, reason or "", str(order.user_id.startswith(SIMULATED_PREFIX)).lower()).inc()
    if order.status not in EVENTS:
        return
    payload = {
        "order_id": order.id, "status": order.status, "total_cents": order.total_cents, "currency": order.currency,
        "payment_method": order.payment_method, "reason": reason, "coupon_id": order.coupon_id,
        "items": [{k: i[k] for k in ("variant_id", "product_id", "category_id", "seller_id", "quantity",
                                     "unit_price_cents")} | {"discount_cents": i.get("discount_cents", 0)} for i in order.items_snapshot],
    }
    add_event(session, build_envelope(f"order.order.{EVENTS[order.status]}.v1", payload, producer="cart-order",
                                      actor=actor, user_id=order.user_id), key=order.id)


def transition(session: Session, order: Order, to: str, actor: Actor, reason: str | None = None) -> None:
    if to not in TRANSITIONS.get(order.status, ()):
        raise ValueError(f"{order.id}: không thể chuyển {order.status} → {to}")
    order.status = to
    order.version += 1
    order.updated_at = datetime.now(timezone.utc)
    if to == "DELIVERED":
        order.delivered_at = order.updated_at
    if to not in OPEN:
        order.expires_at = None
        order.payment_url = None
    record(session, order, actor, reason)


def confirm(session: Session, order: Order, actor: Actor = stock.SYSTEM) -> None:
    stock.commit(session, order)
    transition(session, order, "CONFIRMED", actor)
    amounts: dict[str, int] = {}
    for item in order.items_snapshot:
        shop = item["seller_id"] or HOUSE
        amounts[shop] = amounts.get(shop, 0) + line_cents(item)
    session.add_all(Shipment(order_id=order.id, seller_id=shop, amount_cents=cents) for shop, cents in amounts.items())


def cancel(session: Session, order: Order, reason: str, actor: Actor = stock.SYSTEM, *, paid: bool = False) -> None:
    """`paid`: khách đã trả tiền → job hoàn tiền sẽ xử lý tới khi xong."""
    stock.release(session, order)
    coupons.release(session, order)
    order.cancel_reason = reason
    if paid:
        order.refund_status = "PENDING"
    transition(session, order, "CANCELLED", actor, reason)


def ship(session: Session, order: Order, actor: Actor, seller_id: str | None = None) -> None:
    """Đánh dấu phần của một shop (hoặc mọi shop) đã gửi; đủ mọi shop thì đơn thành `SHIPPED`."""
    if order.status != "CONFIRMED":
        raise ValueError(f"{order.id}: không thể gửi hàng khi đơn {order.status}")
    session.flush()
    waiting = session.scalars(select(Shipment).where(Shipment.order_id == order.id, Shipment.shipped_at.is_(None))).all()
    for shipment in waiting:
        if seller_id in (None, shipment.seller_id):
            shipment.shipped_at = datetime.now(timezone.utc)
    if all(s.shipped_at for s in waiting):
        transition(session, order, "SHIPPED", actor)


def any_shipped(session: Session, order_id: str) -> bool:
    return session.scalar(select(Shipment.order_id).where(
        Shipment.order_id == order_id, Shipment.shipped_at.is_not(None)).limit(1)) is not None
