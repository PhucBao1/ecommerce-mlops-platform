"""Chuyển trạng thái thanh toán. Mọi thay đổi khóa dòng payment, nên mỗi kết quả chỉ áp một lần."""

import logging

from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from prometheus_client import Counter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from payment_sim.models import Payment
from payment_sim.providers import PROVIDERS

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
        PROVIDERS[payment.provider].refund(session, payment)
        set_status(session, payment, "REFUNDED")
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


def refund(session: Session, payment: Payment) -> bool:
    if payment.status == "REFUNDED":
        return True
    if payment.status != "SUCCEEDED" or not PROVIDERS[payment.provider].refund(session, payment):
        return False
    set_status(session, payment, "REFUNDED")
    return True


