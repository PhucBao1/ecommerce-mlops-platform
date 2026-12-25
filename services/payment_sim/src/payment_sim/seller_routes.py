"""Doanh thu và rút tiền của người bán (US-3.13; design doc ledger-and-payout 4.4). `seller_id` chỉ lấy từ token."""

import logging
import random
import uuid
from datetime import datetime
from typing import Literal

from ecom_common.auth import Principal, require_seller
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError
from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from payment_sim import ledger
from payment_sim.db import db
from payment_sim.models import GatewayRecord, LedgerAccount, OrderSettlement, Payment, Payout
from payment_sim.settings import get_settings
from payment_sim.settlements import PAID

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/seller", tags=["seller"])
seller = require_seller()  # không nhận token agent: tiền chỉ người bán tự xem và tự rút (AC4)


class Balance(BaseModel):
    currency: str = "USD"
    held_cents: int = Field(description="Tiền của đơn chưa hoàn thành, chưa trừ phí sàn")
    available_cents: int = Field(description="Có thể rút; âm khi tiền hoàn cho khách vượt số dư")
    paid_out_cents: int


class SettlementOut(BaseModel):
    order_id: str
    status: Literal["HELD", "RELEASED"]
    gross_cents: int
    refunded_cents: int
    fee_cents: int
    net_cents: int
    created_at: datetime
    released_at: datetime | None


class SettlementList(BaseModel):
    items: list[SettlementOut]
    next_page_token: str | None = None


class PayoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_cents: int = Field(gt=0, le=100_000_000)


class PayoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    amount_cents: int
    status: Literal["SUCCEEDED", "FAILED"]
    created_at: datetime


class PayoutList(BaseModel):
    items: list[PayoutOut]


def _sum(session: Session, column, *where) -> int:
    return int(session.scalar(select(func.coalesce(func.sum(column), 0)).where(*where)))


@router.get("/balance", response_model=Balance)
def get_balance(principal: Principal = Depends(seller), session: Session = Depends(db.session)):
    me = principal.seller_id
    # Đơn COD chưa thu tiền thì chưa có gì để giữ
    paid = select(Payment.order_id).where(Payment.order_id == OrderSettlement.order_id, Payment.status.in_(PAID)).exists()
    return Balance(
        held_cents=_sum(session, OrderSettlement.gross_cents - OrderSettlement.refunded_cents,
                        OrderSettlement.seller_id == me, OrderSettlement.status == "HELD", paid),
        available_cents=-ledger.balance(session, "seller", me),
        paid_out_cents=_sum(session, Payout.amount_cents, Payout.seller_id == me, Payout.status == "SUCCEEDED"))


@router.get("/settlements", response_model=SettlementList)
def list_settlements(page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                     principal: Principal = Depends(seller), session: Session = Depends(db.session)):
    key = (OrderSettlement.created_at, OrderSettlement.order_id)
    stmt = select(OrderSettlement).where(OrderSettlement.seller_id == principal.seller_id, OrderSettlement.status != "CANCELLED")
    if (after := decode_token(page_token, 2)) is not None:
        try:
            stmt = stmt.where(tuple_(*key) < tuple_(datetime.fromisoformat(after[0]), after[1]))
        except (TypeError, ValueError):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ") from None
    rows = session.scalars(stmt.order_by(*(c.desc() for c in key)).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(page[-1].created_at.isoformat(), page[-1].order_id) if len(rows) > page_size else None
    return SettlementList(next_page_token=token, items=[SettlementOut(
        **{k: getattr(r, k) for k in SettlementOut.model_fields if k != "net_cents"},
        net_cents=r.gross_cents - r.refunded_cents - r.fee_cents) for r in page])


@router.get("/payouts", response_model=PayoutList)
def list_payouts(principal: Principal = Depends(seller), session: Session = Depends(db.session)):
    rows = session.scalars(select(Payout).where(Payout.seller_id == principal.seller_id)
                           .order_by(Payout.created_at.desc()).limit(50))
    return PayoutList(items=[PayoutOut.model_validate(r) for r in rows])


@router.post("/payouts", response_model=PayoutOut, status_code=201)
def request_payout(body: PayoutRequest, key: str = Depends(idempotency_key), principal: Principal = Depends(seller),
                   session: Session = Depends(db.session)):
    """Rút tiền giả lập, cổng trả lời ngay. Cổng từ chối thì số dư giữ nguyên."""
    me = principal.seller_id
    claim = claim_key(session, key, scope=f"payout:{me}", request=body.model_dump())
    if claim.done:
        return claim.replay()
    # Khóa tài khoản trước khi đọc số dư: hai lệnh rút cùng lúc phải xếp hàng (AC3)
    account = ledger.account_id(session, "seller", me)
    session.execute(select(LedgerAccount.id).where(LedgerAccount.id == account).with_for_update())
    available = -ledger.balance(session, "seller", me)
    if body.amount_cents > available:
        raise ProblemError(409, "INSUFFICIENT_BALANCE", "Số dư có thể rút không đủ",
                           errors=[{"field": "amount_cents", "code": "INSUFFICIENT_BALANCE", "available": available}])
    failed = random.random() < get_settings().sim_payout_fail_rate
    payout = Payout(id=f"pyo_{uuid.uuid4().hex}", seller_id=me, amount_cents=body.amount_cents,
                    status="FAILED" if failed else "SUCCEEDED", requested_by=principal.user_id)
    session.add(payout)
    session.flush()
    session.refresh(payout)
    if not failed:
        session.add(GatewayRecord(provider_ref=payout.id, status="PAID_OUT", amount_cents=payout.amount_cents))
        ledger.post(session, "payout", payout.id, [("seller", me, payout.amount_cents), ("gateway", "", -payout.amount_cents)])
    add_event(session, build_envelope(f"payment.payout.{payout.status.lower()}.v1", {
        "payout_id": payout.id, "seller_id": me, "amount_cents": payout.amount_cents, "currency": "USD",
    }, producer="payment-sim", actor=Actor(type="user", id=principal.user_id), user_id=principal.user_id), key=me)
    out = PayoutOut.model_validate(payout)
    save_response(session, claim, 201, out.model_dump(mode="json"))
    session.commit()
    logger.info("payout", extra={"payout_id": payout.id, "status": payout.status})
    return out
