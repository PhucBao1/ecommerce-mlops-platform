"""Tiền của từng đơn theo người bán: giữ hộ, rồi nhả khi đơn hoàn thành (design doc ledger-and-payout 4.2–4.3).

Khóa luôn theo thứ tự payment → settlement. Event các topic khác nhau tới không theo thứ tự, nên mọi handler
đều tự tạo dòng còn thiếu.
"""

import logging
from collections import defaultdict
from datetime import datetime, timezone

from ecom_events.consumer import handler
from ecom_events.envelope import Envelope
from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from payment_sim import ledger
from payment_sim.db import db
from payment_sim.models import OrderSettlement, Payment
from payment_sim.settings import get_settings

logger = logging.getLogger(__name__)
GROUP = "payment-settlement"
HOUSE = "house"  # sản phẩm không có người bán: sàn tự bán
PAID = ("SUCCEEDED", "REFUNDED")


def fee_of(net_cents: int, fee_bps: int) -> int:
    return net_cents * fee_bps // 10_000


def _lock_payment(session: Session, order_id: str) -> Payment | None:
    return session.scalar(select(Payment).where(Payment.order_id == order_id).with_for_update()
                          .execution_options(populate_existing=True))


def of_order(session: Session, order_id: str, seller_id: str | None = None) -> list[OrderSettlement]:
    query = select(OrderSettlement).where(OrderSettlement.order_id == order_id).order_by(OrderSettlement.seller_id)
    if seller_id is not None:
        query = query.where(OrderSettlement.seller_id == seller_id)
    return list(session.scalars(query.with_for_update().execution_options(populate_existing=True)))


def _ensure(session: Session, payload: dict, payment: Payment | None) -> list[OrderSettlement]:
    gross: dict[str, int] = defaultdict(int)
    for item in payload["items"]:
        gross[item["seller_id"] or HOUSE] += item["unit_price_cents"] * item["quantity"] - item.get("discount_cents", 0)
    refunded = payment is not None and payment.status == "REFUNDED"
    for seller_id, cents in sorted(gross.items()):
        session.execute(insert(OrderSettlement).values(
            order_id=payload["order_id"], seller_id=seller_id, gross_cents=cents, refunded_cents=cents if refunded else 0,
            fee_bps=get_settings().platform_fee_bps).on_conflict_do_nothing())
    return of_order(session, payload["order_id"])


@handler("order.order.confirmed.v1", group=GROUP)
def on_confirmed(envelope: Envelope, session: Session) -> None:
    _ensure(session, envelope.payload, _lock_payment(session, envelope.payload["order_id"]))


@handler("order.order.cancelled.v1", group=GROUP)
def on_cancelled(envelope: Envelope, session: Session) -> None:
    for row in _ensure(session, envelope.payload, _lock_payment(session, envelope.payload["order_id"])):
        row.status = "CANCELLED"


@handler("order.order.completed.v1", group=GROUP)
def on_completed(envelope: Envelope, session: Session) -> None:
    payment = _lock_payment(session, envelope.payload["order_id"])
    rows = _ensure(session, envelope.payload, payment)
    for row in rows:
        row.completed_at = row.completed_at or envelope.occurred_at
    _release(session, payment, rows)


def _release(session: Session, payment: Payment | None, rows: list[OrderSettlement]) -> int:
    """Nhả tiền giữ của đơn đã hoàn thành. COD chưa ghi nhận tiền thì chờ `release_due` làm sau."""
    if payment is None or payment.status not in PAID:
        return 0
    done = 0
    for row in rows:
        if row.status != "HELD" or row.completed_at is None:
            continue
        net = row.gross_cents - row.refunded_cents
        row.fee_cents = fee_of(net, row.fee_bps)
        ledger.post(session, "release", f"{row.order_id}:{row.seller_id}", [
            ("held", row.order_id, net), ("seller", row.seller_id, row.fee_cents - net), ("fee", "", -row.fee_cents)])
        row.status = "RELEASED"
        row.released_at = datetime.now(timezone.utc)
        done += 1
    return done


def release_due(limit: int = 200) -> int:
    """Đơn đã hoàn thành nhưng lúc đó chưa thấy thanh toán (COD ghi nhận tiền qua job riêng)."""
    paid = exists().where(Payment.order_id == OrderSettlement.order_id, Payment.status.in_(PAID))
    with db.factory() as session:
        orders = session.scalars(select(OrderSettlement.order_id).where(
            OrderSettlement.status == "HELD", OrderSettlement.completed_at.is_not(None), paid).distinct().limit(limit)).all()
    done = 0
    for order_id in orders:
        with db.factory() as session, session.begin():
            payment = _lock_payment(session, order_id)
            done += _release(session, payment, of_order(session, order_id))
    return done


def refund_entries(session: Session, payment: Payment, amount: int, seller_id: str | None) -> list[ledger.Entry] | None:
    """Tiền hoàn lấy từ đâu; None nếu không hoàn được. Cập nhật luôn số đã hoàn của người bán.

    Đơn chưa hoàn thành: lấy từ tiền đang giữ. Đã hoàn thành: người bán trả phần của mình, sàn trả lại phí.
    """
    rows = of_order(session, payment.order_id, seller_id)
    if seller_id is None:
        if any(r.status == "RELEASED" for r in rows) or (rows and amount != payment.amount_cents):
            return None  # phải nói rõ hoàn phần của người bán nào
        for row in rows:
            row.refunded_cents = row.gross_cents
        return [("held", payment.order_id, amount), ("gateway", "", -amount)]
    if not rows or amount > rows[0].gross_cents - rows[0].refunded_cents:
        return None
    [row] = rows
    row.refunded_cents += amount
    if row.status != "RELEASED":
        return [("held", payment.order_id, amount), ("gateway", "", -amount)]
    # Phí trả lại = phí cũ − phí của phần còn lại, nên trả nhiều lần cũng không lệch cent nào
    fee_left = fee_of(row.gross_cents - row.refunded_cents, row.fee_bps)
    fee_back, row.fee_cents = row.fee_cents - fee_left, fee_left
    return [("seller", seller_id, amount - fee_back), ("fee", "", fee_back), ("gateway", "", -amount)]
