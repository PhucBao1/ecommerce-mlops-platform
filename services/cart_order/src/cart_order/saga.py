"""Saga thanh toán: nhận event của payment-sim và các job nền (design doc 4.3, 4.6)."""

import logging
from datetime import datetime, timedelta, timezone

from ecom_common.idempotency import cleanup_keys
from ecom_events.consumer import handler
from ecom_events.envelope import SIMULATED_PREFIX, Envelope
from prometheus_client import Gauge
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from cart_order import stock
from cart_order.agent_checkout import release_mandates
from cart_order.clients import PaymentUnavailable, get_payments
from cart_order.db import db
from cart_order.models import OPEN, Order, Return, Shipment
from cart_order.orders import cancel, confirm, lock_order, ship, transition
from cart_order.returns import OPEN as OPEN_RETURN
from cart_order.returns import RECEIVED, advance_returns, open_returns, settle_returns
from cart_order.settings import get_settings

logger = logging.getLogger(__name__)
GROUP = "cart-order-saga"
MISMATCH = Gauge("orders_payment_mismatch", "Đơn lệch trạng thái với thanh toán (đối soát)")


def _now() -> datetime:
    return datetime.now(timezone.utc)


@handler("payment.payment.succeeded.v1", group=GROUP)
def on_payment_succeeded(envelope: Envelope, session: Session) -> None:
    payload = envelope.payload
    order = lock_order(session, payload["order_id"])
    if order is None or payload["provider"] == "cod":  # COD thu lúc giao, không đổi trạng thái đơn
        return
    order.payment_id = payload["payment_id"]
    if order.status in OPEN:
        if payload["amount_cents"] != order.total_cents:
            logger.error("payment_amount_mismatch", extra={"order_id": order.id})
            return  # không giao hàng cho số tiền sai; job đối soát báo động
        confirm(session, order)
    elif order.status in ("CANCELLED", "REJECTED") and order.refund_status == "NONE":
        order.refund_status = "PENDING"  # tiền tới sau khi đơn đã hủy: trả lại, không hồi sinh đơn


@handler("payment.payment.failed.v1", group=GROUP)
def on_payment_failed(envelope: Envelope, session: Session) -> None:
    order = lock_order(session, envelope.payload["order_id"])
    if order is not None and order.status in OPEN:
        order.payment_id = envelope.payload["payment_id"]
        cancel(session, order, "PAYMENT_FAILED")


def close_unpaid(session: Session, order_id: str, payment: dict | None, reason: str, actor=stock.SYSTEM) -> Order:
    """Sau khi payment-sim đã đóng giao dịch: đơn đã trả tiền thì xác nhận, chưa thì hủy."""
    order = lock_order(session, order_id)
    if order.status in OPEN:
        if payment:
            order.payment_id = payment["id"]
        paid = bool(payment) and payment["status"] == "SUCCEEDED"
        if paid and payment["amount_cents"] == order.total_cents:
            confirm(session, order)
        else:
            cancel(session, order, reason, actor, paid=paid)
    return order


def expire_orders(limit: int = 100) -> int:
    """Đơn quá hạn giữ hàng. Quét cả `PENDING`: service có thể chết giữa lúc giữ hàng và gọi thanh toán."""
    with db.factory() as session:
        ids = session.scalars(select(Order.id).where(Order.status.in_(OPEN), Order.expires_at < _now())
                              .order_by(Order.expires_at).limit(limit)).all()
    done = 0
    for order_id in ids:
        try:
            payment = get_payments().cancel(order_id)
        except PaymentUnavailable as exc:
            logger.warning("expire_payment_unavailable", extra={"order_id": order_id, "error": str(exc)})
            continue  # chưa biết khách đã trả hay chưa → không hủy, vòng sau thử lại
        with db.factory() as session, session.begin():
            close_unpaid(session, order_id, payment, "EXPIRED")
        done += 1
    return done


def settle_payments(limit: int = 100) -> int:
    """Việc với tiền còn dang dở: hoàn tiền đơn đã hủy, ghi nhận tiền COD của đơn đã giao."""
    with db.factory() as session:
        rows = session.scalars(select(Order).where(or_(
            Order.refund_status == "PENDING",
            Order.status.in_(RECEIVED) & (Order.payment_method == "cod") & Order.payment_id.is_(None),
        )).limit(limit)).all()
    return sum(settle_order(o.id) for o in rows)


def settle_order(order_id: str) -> bool:
    """Gọi payment-sim ngoài transaction (khóa idempotency suy từ mã đơn nên gọi lại an toàn), rồi ghi kết quả."""
    with db.factory() as session:
        order = session.get(Order, order_id)
    try:
        if order.refund_status == "PENDING":
            get_payments().refund(order.payment_id, order.id)
            changes = {"refund_status": "DONE"}
        elif order.status in RECEIVED and order.payment_method == "cod" and order.payment_id is None:
            payment = get_payments().create(order_id=order.id, user_id=order.user_id, provider="cod",
                                            amount_cents=order.total_cents)
            changes = {"payment_id": payment["id"]}
        else:
            return False
    except PaymentUnavailable as exc:
        logger.warning("settle_payment_failed", extra={"order_id": order_id, "error": str(exc)})
        return False
    with db.factory() as session, session.begin():
        locked = lock_order(session, order_id)
        for field, value in changes.items():
            setattr(locked, field, value)
    return True


def simulate_shipping(limit: int = 200) -> int:
    s, moved = get_settings(), 0
    if s.auto_deliver_seconds > 0:
        with db.factory() as session, session.begin():
            for order in session.scalars(select(Order).where(
                    Order.status == "SHIPPED", Order.updated_at < _now() - timedelta(seconds=s.auto_deliver_seconds))
                    .limit(limit).with_for_update(skip_locked=True)):
                transition(session, order, "DELIVERED", stock.SYSTEM)
                moved += 1
    if s.auto_ship_seconds > 0:
        with db.factory() as session, session.begin():
            for order, seller_id in session.execute(select(Order, Shipment.seller_id).join(Shipment).where(
                    Order.status == "CONFIRMED", Shipment.shipped_at.is_(None),
                    Shipment.created_at < _now() - timedelta(seconds=s.auto_ship_seconds),
                    Shipment.seller_id.not_in(s.manual_sellers) | Order.user_id.startswith(SIMULATED_PREFIX))
                    .order_by(Order.id).limit(limit).with_for_update(of=Order, skip_locked=True)).all():
                ship(session, order, stock.SYSTEM, seller_id)
                moved += order.status == "SHIPPED"
    return moved


def complete_orders(limit: int = 200) -> int:
    """Khách không bấm "Đã nhận được hàng" thì tự hoàn thành sau `auto_complete_seconds` (US-3.13 AC1), trừ khi còn trả hàng (AC2)."""
    seconds = get_settings().auto_complete_seconds
    if seconds <= 0:
        return 0
    with db.factory() as session, session.begin():
        rows = session.scalars(select(Order).where(
            Order.status == "DELIVERED", Order.delivered_at < _now() - timedelta(seconds=seconds),
            ~exists().where(Return.order_id == Order.id, Return.status.in_(OPEN_RETURN)))
            .order_by(Order.delivered_at).limit(limit).with_for_update(skip_locked=True)).all()
        blocked = open_returns(session, [o.id for o in rows])  # yêu cầu vừa tạo trong lúc chờ khóa
        for order in rows:
            if order.id not in blocked:
                transition(session, order, "COMPLETED", stock.SYSTEM)
    return len(rows) - len(blocked)


def reconcile(days: int = 2, batch: int = 100) -> list[str]:
    """Đối soát: đơn xác nhận phải có thanh toán thành công, đơn hủy không được còn giữ tiền,
    tiền đã hoàn phải bằng các yêu cầu trả đã xong."""
    bad: list[str] = []
    settled = _now() - timedelta(minutes=5)  # bỏ qua đơn vừa đổi, event có thể còn trên đường
    with db.factory() as session:
        orders = session.scalars(select(Order).where(
            Order.payment_method == "simulated", Order.status.not_in(OPEN), Order.updated_at < settled,
            Order.created_at > _now() - timedelta(days=days))).all()
    for i in range(0, len(orders), batch):
        chunk = orders[i:i + batch]
        payments = get_payments().by_orders([o.id for o in chunk])
        with db.factory() as session:
            returned = dict(session.execute(select(Return.order_id, func.sum(Return.refund_cents)).where(
                Return.order_id.in_([o.id for o in chunk]), Return.status == "REFUNDED").group_by(Return.order_id)).all())
            refunding = set(session.scalars(select(Return.order_id).where(
                Return.order_id.in_([o.id for o in chunk]), Return.status == "REFUNDING")))
        for o in chunk:
            payment = payments.get(o.id, {})
            status = payment.get("status")
            paid = o.status in ("CONFIRMED", "SHIPPED", *RECEIVED)
            back = returned.get(o.id, 0)
            holds = status == "SUCCEEDED" or (paid and status == "REFUNDED" and back == o.total_cents)
            wrong = paid and holds and (payment["amount_cents"] != o.total_cents or
                                        (o.id not in refunding and payment.get("refunded_cents", 0) != back))
            if holds != paid or wrong:
                bad.append(o.id)
                logger.error("order_payment_mismatch", extra={"order_id": o.id, "order_status": o.status,
                                                              "payment_status": status})
    MISMATCH.set(len(bad))
    return bad


def cleanup() -> None:
    with db.factory() as session, session.begin():
        cleanup_keys(session)


JOBS = {
    "release-mandates": (30, release_mandates),
    "expire-orders": (60, expire_orders),
    "settle-payments": (15, settle_payments),
    "simulate-shipping": (15, simulate_shipping),
    "complete-orders": (60, complete_orders),
    "advance-returns": (30, advance_returns),
    "settle-returns": (15, settle_returns),
    "reconcile": (24 * 3600, reconcile),
    "cleanup-idempotency": (3600, cleanup),
}
