"""API payment-sim (design doc 4.3)."""

import logging
import uuid
from typing import Literal
from urllib.parse import urlsplit

from ecom_common.auth import Principal, require_service
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from prometheus_client import Counter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from payment_sim.db import db
from payment_sim.models import Payment, PaymentCallback
from payment_sim.providers import PROVIDERS
from payment_sim.service import apply_outcome, cancel, lock, refund, set_status
from payment_sim.settings import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["payments"])
CALLBACKS = Counter("payment_callbacks_total", "IPN nhận được", ["provider", "outcome"])
cart_order = require_service("svc-cart-order")


class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(pattern=r"^ord_[0-9a-z]{8,32}$")
    user_id: str = Field(max_length=64, description="Chủ đơn, do cart-order lấy từ JWT của khách")
    provider: Literal["simulated", "cod"]
    amount_cents: int = Field(gt=0)
    return_url: str | None = None


class RefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_cents: int | None = Field(default=None, gt=0, description="Bỏ trống: hoàn phần còn lại")
    return_id: str | None = Field(default=None, max_length=40)
    seller_id: str | None = Field(default=None, max_length=64)


class PaymentOut(BaseModel):
    id: str
    order_id: str
    provider: str
    status: Literal["CREATED", "SUCCEEDED", "FAILED", "CANCELLED", "REFUNDED"]
    amount_cents: int
    refunded_cents: int
    currency: str
    redirect_url: str | None


class PaymentList(BaseModel):
    items: list[PaymentOut]


class IpnResult(BaseModel):
    outcome: str


def to_out(p: Payment) -> PaymentOut:
    redirect = f"{get_settings().public_base_url}/pay/{p.id}" if p.provider == "simulated" and p.status == "CREATED" else None
    return PaymentOut(id=p.id, order_id=p.order_id, provider=p.provider, status=p.status,
                      amount_cents=p.amount_cents, refunded_cents=p.refunded_cents, currency=p.currency, redirect_url=redirect)


def _check_return_url(url: str | None) -> None:
    if url is None:
        return
    parts = urlsplit(url)
    if f"{parts.scheme}://{parts.netloc}" not in get_settings().allowed_return_origins:
        raise ProblemError(400, "INVALID_RETURN_URL", "return_url không thuộc cửa hàng")


@router.post("/payments", response_model=PaymentOut, status_code=201)
def create_payment(body: PaymentCreate, background: BackgroundTasks, key: str = Depends(idempotency_key),
                   principal: Principal = Depends(cart_order), session: Session = Depends(db.session)):
    _check_return_url(body.return_url)
    claim = claim_key(session, key, scope=f"payments:{principal.actor.id}", request=body.model_dump())
    if claim.done:
        return claim.replay()
    payment = lock(session, Payment.order_id == body.order_id)
    if payment is None:
        payment = Payment(id=f"pay_{uuid.uuid4().hex}", order_id=body.order_id, user_id=body.user_id,
                          provider=body.provider, amount_cents=body.amount_cents, refunded_cents=0, currency="USD",
                          status="CREATED", version=1, return_url=body.return_url)
        created = PROVIDERS[body.provider].create(session, payment)
        payment.provider_ref = created.provider_ref
        session.add(payment)
        if created.status != "CREATED":
            set_status(session, payment, created.status)
        elif get_settings().sim_auto_pay:
            background.add_task(PROVIDERS["simulated"].settle_later, payment.provider_ref, payment.amount_cents)
    elif (payment.amount_cents, payment.provider, payment.user_id) != (body.amount_cents, body.provider, body.user_id):
        raise ProblemError(409, "PAYMENT_MISMATCH", "Đơn đã có thanh toán với nội dung khác")
    out = to_out(payment)
    save_response(session, claim, 201, out.model_dump())
    session.commit()
    return out


@router.get("/payments/{payment_id}", response_model=PaymentOut)
def get_payment(payment_id: str, _: Principal = Depends(cart_order), session: Session = Depends(db.session)):
    payment = session.get(Payment, payment_id)
    if payment is None:
        raise not_found("thanh toán")
    return to_out(payment)


@router.get("/payments", response_model=PaymentList)
def list_payments(order_ids: str = Query(description="Tối đa 100 ID đơn, cách nhau dấu phẩy"),
                  _: Principal = Depends(cart_order), session: Session = Depends(db.session)):
    """Cho job đối soát của cart-order."""
    ids = [i for i in order_ids.split(",") if i][:100]
    return PaymentList(items=[to_out(p) for p in session.scalars(select(Payment).where(Payment.order_id.in_(ids)))])


@router.post("/payments/by-order/{order_id}:cancel", response_model=PaymentOut)
def cancel_payment(order_id: str, _: Principal = Depends(cart_order), session: Session = Depends(db.session)):
    """Hỏi cổng trạng thái cuối, chưa trả thì đóng lại. Gọi lại an toàn: kết quả đã chốt thì giữ nguyên.

    Client **phải** đọc `status` trả về: `SUCCEEDED` nghĩa là khách đã trả tiền trước khi kịp hủy.
    """
    payment = lock(session, Payment.order_id == order_id)
    if payment is None:
        raise not_found("thanh toán của đơn")
    cancel(session, payment)
    session.commit()
    return to_out(payment)


@router.post("/payments/{payment_id}:refund", response_model=PaymentOut)
def refund_payment(payment_id: str, body: RefundRequest | None = None, key: str = Depends(idempotency_key),
                   principal: Principal = Depends(cart_order), session: Session = Depends(db.session)):
    claim = claim_key(session, key, scope=f"refund:{principal.actor.id}", 
                      request={"payment_id": payment_id, **(body.model_dump(exclude_none=True) if body else {})})
    if claim.done:
        return claim.replay()
    payment = lock(session, Payment.id == payment_id)
    if payment is None:
        raise not_found("thanh toán")
    if not refund(session, payment, **(body.model_dump() if body else {})):
        raise ProblemError(409, "NOT_REFUNDABLE", f"Thanh toán {payment.status}, còn hoàn được {payment.amount_cents - payment.refunded_cents} cent")
    out = to_out(payment)
    save_response(session, claim, 200, out.model_dump())
    session.commit()
    return out


@router.post("/providers/{name}/ipn", response_model=IpnResult)
def receive_ipn(name: str, params: dict, response: Response, session: Session = Depends(db.session)):
    """Callback từ cổng: không có JWT, thay bằng chữ ký HMAC và khớp số tiền (THREAT_MODEL C2)."""
    provider = PROVIDERS.get(name)
    if provider is None:
        raise not_found("cổng thanh toán")
    result = provider.verify_callback(params)
    payment = lock(session, Payment.provider_ref == result.provider_ref) if result.signature_ok else None
    if not result.signature_ok:
        outcome, response.status_code = "bad_signature", 400
    elif payment is None or payment.provider != name:
        outcome, response.status_code = "unknown_payment", 404
    elif result.amount_cents != (payment.provider_amount or payment.amount_cents):
        outcome, response.status_code = "amount_mismatch", 400
    else:
        outcome = apply_outcome(session, payment, result.outcome)
    # Lưu mọi callback làm bằng chứng, kể cả giả; cắt bớt để kẻ gửi rác không làm phình DB
    raw = {str(k)[:50]: str(v)[:200] for k, v in list(params.items())[:20]}
    session.add(PaymentCallback(payment_id=payment.id if payment else None, provider=name, raw=raw,
                                signature_ok=result.signature_ok, outcome=outcome))
    session.commit()
    CALLBACKS.labels(name, outcome).inc()
    if outcome in ("bad_signature", "amount_mismatch"):
        logger.warning("payment_callback_rejected", extra={"provider": name, "outcome": outcome})
    return IpnResult(outcome=outcome)
