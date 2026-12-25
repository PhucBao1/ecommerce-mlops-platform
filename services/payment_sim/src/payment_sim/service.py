"""Chuyển trạng thái thanh toán. Mọi thay đổi khóa dòng payment, nên mỗi kết quả chỉ áp một lần."""

import logging
import uuid

from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from prometheus_client import Counter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from payment_sim import ledger
from payment_sim.models import Payment, Refund
from payment_sim.providers import PROVIDERS
from payment_sim.settlements import refund_entries

logger = logging.getLogger(__name__)
SYSTEM = Actor(type="system", id="payment-sim")
STATUS = Counter("payments_total", "Thanh toán theo trạng thái cuối", ["provider", "status"])


def lock(session: Session, condition) -> Payment | None:
    return session.scalar(select(Payment).where(condition).with_for_update()
                          .execution_options(populate_existing=True))


def set_status(session: Session, payment: Payment, status: str) -> None:
    payment.status = status
    payment.version += 1
    payment.updated_at = func.now()
    STATUS.labels(payment.provider, status).inc()
    if status == "SUCCEEDED":
        session.flush()
        ledger.record_charge(session, payment)
    if status in ("SUCCEEDED", "FAILED"):
        event = build_envelope(
            f"payment.payment.{status.lower()}.v1",
            {"payment_id": payment.id, "order_id": payment.order_id, "provider": payment.provider,
             "amount_cents": payment.amount_cents, "currency": payment.currency},
            producer="payment-sim", actor=SYSTEM, user_id=payment.user_id)
        add_event(session, event, key=payment.order_id)


def apply_outcome(session: Session, payment: Payment, outcome: str) -> str:
    """Áp kết quả từ cổng. `payment` đã được khóa. Trả nhãn để log/đếm."""
    if outcome == "PENDING":
        return "pending"
    if payment.status == "CREATED":
        set_status(session, payment, outcome)
        return "applied"
    if payment.status == "CANCELLED" and outcome == "SUCCEEDED":
        # Tiền tới sau khi đã hủy: trả lại, không hồi sinh đơn
        ledger.record_charge(session, payment)
        if not _pay_back(session, payment, payment.amount_cents, None, None):
            logger.error("late_payment_refund_failed", extra={"payment_id": payment.id})
            return "late_refund_failed"  # sổ cái đã ghi khoản thu nên đối soát sẽ báo tới khi có người xử lý
        logger.warning("late_payment_refunded", extra={"payment_id": payment.id})
        return "late_refunded"
    return "duplicate"


def cancel(session: Session, payment: Payment) -> None:
    """Đóng ở cổng trước rồi mới hủy ở đây. Khách đã kịp trả thì payment thành SUCCEEDED, không bị hủy."""
    if payment.status != "CREATED":
        return
    if PROVIDERS[payment.provider].close(session, payment.provider_ref) == "SUCCEEDED":
        apply_outcome(session, payment, "SUCCEEDED")
    else:
        set_status(session, payment, "CANCELLED")


def refund(session: Session, payment: Payment, amount_cents: int | None = None, *, return_id: str | None = None,
           seller_id: str | None = None) -> bool:
    """Hoàn tiền; bỏ trống `amount_cents` là hoàn phần còn lại. `payment` đã được khóa.

    Cùng `return_id` chỉ hoàn một lần, kể cả khi gọi lại bằng khóa idempotency khác.
    """
    if return_id and (done := session.scalar(select(Refund).where(Refund.return_id == return_id))):
        return done.payment_id == payment.id and amount_cents in (None, done.amount_cents)
    left = payment.amount_cents - payment.refunded_cents
    if amount_cents is None:
        if payment.status == "REFUNDED":
            return True
        amount_cents = left
    if payment.status != "SUCCEEDED" or amount_cents > left:
        return False
    return _pay_back(session, payment, amount_cents, return_id, seller_id)


def _pay_back(session: Session, payment: Payment, amount: int, return_id: str | None, seller_id: str | None) -> bool:
    savepoint = session.begin_nested()
    entries = refund_entries(session, payment, amount, seller_id)
    if entries is None or not PROVIDERS[payment.provider].refund(session, payment, amount):
        savepoint.rollback()
        return False
    savepoint.commit()
    row = Refund(id=f"rfd_{uuid.uuid4().hex}", payment_id=payment.id, return_id=return_id, seller_id=seller_id,
                 amount_cents=amount)
    session.add(row)
    payment.refunded_cents += amount
    if payment.refunded_cents == payment.amount_cents:
        set_status(session, payment, "REFUNDED")
    else:
        payment.updated_at = func.now()
        payment.version += 1
    session.flush()
    ledger.post(session, "refund", row.id, entries)
    add_event(session, build_envelope("payment.refund.succeeded.v1", {
        "refund_id": row.id, "payment_id": payment.id, "order_id": payment.order_id, "return_id": return_id,
        "seller_id": seller_id, "amount_cents": amount, "currency": payment.currency,
    }, producer="payment-sim", actor=SYSTEM, user_id=payment.user_id), key=payment.order_id)
    return True
