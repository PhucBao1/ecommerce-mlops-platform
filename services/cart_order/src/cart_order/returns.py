"""Trả hàng (US-3.13 AC2, US-3.14, US-3.15; design doc returns). Mọi hàm đổi trạng thái nhận yêu cầu **đã khóa**."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from ecom_common.problems import ProblemError
from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from prometheus_client import Counter, Gauge
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from cart_order import stock
from cart_order.clients import PaymentUnavailable, get_payments
from cart_order.db import db
from cart_order.models import Order, Return, ReturnItem, StockAdjustment
from cart_order.money import line_cents
from cart_order.orders import HOUSE
from cart_order.settings import get_settings

logger = logging.getLogger(__name__)
RECEIVED = ("DELIVERED", "COMPLETED")  # hàng đã tới tay khách
OPEN = ("REQUESTED", "APPROVED", "SENT", "ESCALATED", "REFUNDING")  # còn mở thì đơn chưa hoàn thành
TRANSITIONS = {
    "REQUESTED": {"APPROVED", "REFUNDING", "REJECTED", "CANCELLED"},
    "APPROVED": {"SENT", "REFUNDING", "ESCALATED", "CANCELLED"},
    "SENT": {"REFUNDING", "ESCALATED"},
    "REJECTED": {"ESCALATED"},
    "ESCALATED": {"REFUNDING", "CLOSED"},
    "REFUNDING": {"REFUNDED"},
}
EVENTS = {"REQUESTED": "requested", "APPROVED": "approved", "REJECTED": "rejected", "REFUNDED": "refunded"}
RETURNS = Counter("returns_total", "Yêu cầu trả hàng theo trạng thái đi qua", ["status"])
STUCK = Gauge("returns_refund_stuck", "Yêu cầu trả chờ hoàn tiền quá 1 giờ")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def shop_of(item: dict) -> str:
    return item["seller_id"] or HOUSE


def lock_return(session: Session, return_id: str) -> Return | None:
    return session.scalar(select(Return).where(Return.id == return_id).with_for_update(of=Return)
                          .execution_options(populate_existing=True))


def _record(session: Session, ret: Return, actor: Actor) -> None:
    RETURNS.labels(ret.status).inc()
    if ret.status not in EVENTS:
        return
    products = {i["variant_id"]: i["product_id"] for i in ret.order.items_snapshot}
    add_event(session, build_envelope(f"order.return.{EVENTS[ret.status]}.v1", {
        "return_id": ret.id, "order_id": ret.order_id, "seller_id": ret.seller_id, "kind": ret.kind, "reason": ret.reason,
        "refund_cents": ret.refund_cents, "currency": ret.order.currency,
        "items": [{"variant_id": i.variant_id, "product_id": products[i.variant_id], "quantity": i.quantity} for i in ret.items],
    }, producer="cart-order", actor=actor, user_id=ret.user_id), key=ret.order_id)


def move(session: Session, ret: Return, to: str, actor: Actor) -> None:
    if to not in TRANSITIONS.get(ret.status, ()):
        raise ProblemError(409, "INVALID_TRANSITION", f"Yêu cầu trả đang ở trạng thái {ret.status}")
    s = get_settings()
    wait = {"APPROVED": s.return_send_seconds, "SENT": s.return_send_seconds, "REJECTED": s.return_send_seconds}.get(to)
    ret.status = to
    ret.version += 1
    ret.updated_at = _now()
    ret.deadline_at = ret.updated_at + timedelta(seconds=wait) if wait else None
    _record(session, ret, actor)


def window_end(order: Order) -> datetime | None:
    if order.status not in RECEIVED:
        return None
    return (order.delivered_at or order.updated_at) + timedelta(days=get_settings().return_window_days)


def _taken(session: Session, order_id: str) -> dict[str, tuple[int, int]]:
    """{variant: (số lượng, tiền)} đã nằm trong yêu cầu khác. Bị từ chối vẫn tính: khách khiếu nại chứ không gửi lại từ đầu."""
    rows = session.execute(select(ReturnItem.variant_id, func.sum(ReturnItem.quantity), func.sum(ReturnItem.refund_cents))
                           .join(Return).where(Return.order_id == order_id, Return.status != "CANCELLED")
                           .group_by(ReturnItem.variant_id))
    return {v: (int(q), int(cents)) for v, q, cents in rows}


def returnable(session: Session, order: Order) -> dict[str, int]:
    end = window_end(order)
    if end is None or end <= _now():
        return {}
    taken = _taken(session, order.id)
    left = {i["variant_id"]: i["quantity"] - taken.get(i["variant_id"], (0, 0))[0] for i in order.items_snapshot}
    return {v: q for v, q in left.items() if q > 0}


def request(session: Session, order: Order, wanted: dict[str, int], *, kind: str, reason: str, note: str, actor: Actor) -> Return:
    """`order` đã khóa, nên hai yêu cầu cùng lúc không trả quá số đã mua (US-3.14 AC4)."""
    end = window_end(order)
    if end is None:
        raise ProblemError(409, "NOT_DELIVERED", "Đơn chưa được giao")
    if end <= _now():
        raise ProblemError(409, "RETURN_WINDOW_CLOSED", f"Đã quá {get_settings().return_window_days} ngày kể từ lúc giao")
    lines = {i["variant_id"]: i for i in order.items_snapshot}
    if unknown := [v for v in wanted if v not in lines]:
        raise ProblemError(400, "INVALID_REQUEST", "Đơn không có sản phẩm này", errors=[{"field": v, "code": "NOT_IN_ORDER"} for v in unknown])
    shops = {shop_of(lines[v]) for v in wanted}
    if len(shops) > 1:
        raise ProblemError(400, "RETURN_ONE_SHOP", "Mỗi yêu cầu chỉ gồm hàng của một shop")
    taken, items = _taken(session, order.id), []
    for variant, quantity in wanted.items():
        bought, paid = lines[variant]["quantity"], line_cents(lines[variant])
        gone, given = taken.get(variant, (0, 0))
        if gone + quantity > bought:
            raise ProblemError(409, "RETURN_QUANTITY_EXCEEDED", "Trả nhiều hơn số còn trả được",
                               errors=[{"field": variant, "code": "MAX_EXCEEDED", "max": bought - gone}])
        # Món cuối nhận phần còn lại: trả hết thì đúng bằng số đã trả (US-3.14 AC3)
        cents = paid - given if gone + quantity == bought else paid * quantity // bought
        items.append(ReturnItem(variant_id=variant, quantity=quantity, refund_cents=cents))
    ret = Return(id=f"ret_{uuid.uuid4().hex}", order=order, seller_id=shops.pop(), user_id=order.user_id, kind=kind, reason=reason,
                 note=note, status="REQUESTED", refund_cents=sum(i.refund_cents for i in items), items=items, version=1,
                 deadline_at=_now() + timedelta(seconds=get_settings().return_response_seconds))
    session.add(ret)
    session.flush()
    _record(session, ret, actor)
    return ret


def approve(session: Session, ret: Return, actor: Actor) -> None:
    if ret.status != "REQUESTED":
        raise ProblemError(409, "INVALID_TRANSITION", f"Yêu cầu trả đang ở trạng thái {ret.status}")
    move(session, ret, "APPROVED", actor)
    if ret.kind == "REFUND_ONLY":
        move(session, ret, "REFUNDING", actor)


def refund_after(session: Session, ret: Return, actor: Actor, condition: str | None) -> None:
    """Chấp nhận hoàn tiền. Hàng còn bán được thì về kho; `None` là không ai kiểm hàng nên không cộng."""
    move(session, ret, "REFUNDING", actor)
    ret.condition = condition
    if condition != "resellable":
        return
    for item in ret.items:
        on_hand = stock.adjust(session, item.variant_id, item.quantity, actor)
        session.add(StockAdjustment(seller_id=ret.seller_id, variant_id=item.variant_id, quantity=item.quantity, reason="return",
                                    on_hand_after=on_hand, actor=actor.model_dump()))


def receive(session: Session, ret: Return, actor: Actor, condition: str | None) -> None:
    if ret.status not in ("APPROVED", "SENT"):
        raise ProblemError(409, "INVALID_TRANSITION", f"Yêu cầu trả đang ở trạng thái {ret.status}")
    refund_after(session, ret, actor, condition)


def settle_return(return_id: str) -> bool:
    """Gọi hoàn tiền ngoài transaction; khóa suy từ mã yêu cầu nên gọi lại không hoàn hai lần."""
    with db.factory() as session:
        ret = session.get(Return, return_id)
        if ret is None or ret.status != "REFUNDING":
            return False
        payment_id, order_id, seller_id, cents = ret.order.payment_id, ret.order_id, ret.seller_id, ret.refund_cents
    if payment_id is None:
        return False  # COD chưa ghi nhận tiền: job settle-payments làm trước
    try:
        if cents:
            get_payments().refund_part(payment_id, return_id, seller_id, cents)
    except PaymentUnavailable as exc:
        logger.warning("return_refund_failed", extra={"return_id": return_id, "order_id": order_id, "error": str(exc)})
        return False
    with db.factory() as session, session.begin():
        ret = lock_return(session, return_id)
        if ret.status == "REFUNDING":
            move(session, ret, "REFUNDED", stock.SYSTEM)
    return True


def settle_returns(limit: int = 100) -> int:
    with db.factory() as session:
        rows = session.execute(select(Return.id, Return.updated_at).where(Return.status == "REFUNDING").order_by(Return.updated_at).limit(limit)).all()
    STUCK.set(sum(r.updated_at < _now() - timedelta(hours=1) for r in rows))
    return sum(settle_return(r.id) for r in rows)


def advance_returns(limit: int = 100) -> int:
    """Hết hạn: người bán không trả lời → duyệt (US-3.15 AC1); khách không gửi hàng → hủy; người bán không xác nhận → hoàn tiền.

    Shop không có người thao tác thì trả lời sau `auto_return_seconds`, như vận chuyển giả lập.
    """
    s = get_settings()
    due = Return.deadline_at < _now()
    if s.auto_return_seconds > 0:
        due = or_(due, and_(Return.status.in_(("REQUESTED", "SENT")), Return.seller_id.not_in(s.manual_sellers),
                            Return.updated_at < _now() - timedelta(seconds=s.auto_return_seconds)))
    with db.factory() as session, session.begin():
        rows = session.scalars(select(Return).where(Return.status.in_(("REQUESTED", "APPROVED", "SENT")), due)
                               .order_by(Return.updated_at).limit(limit).with_for_update(of=Return, skip_locked=True)).all()
        for ret in rows:
            if ret.status == "REQUESTED":
                approve(session, ret, stock.SYSTEM)
            elif ret.status == "APPROVED":
                move(session, ret, "CANCELLED", stock.SYSTEM)
            else:
                receive(session, ret, stock.SYSTEM, None if ret.seller_id in s.manual_sellers else "resellable")
    return len(rows)


def open_returns(session: Session, order_ids: list[str]) -> set[str]:
    return set(session.scalars(select(Return.order_id).where(Return.order_id.in_(order_ids), Return.status.in_(OPEN))))
