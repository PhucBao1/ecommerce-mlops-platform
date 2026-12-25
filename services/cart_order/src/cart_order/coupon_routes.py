"""Người bán tạo và theo dõi mã giảm giá (US-3.9)."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from ecom_common.auth import Principal, require_seller
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cart_order.db import db
from cart_order.models import Coupon, CouponRedemption
from cart_order.schemas import CouponCode, Input

router = APIRouter(prefix="/v1/seller/coupons", tags=["seller"])
promote = require_seller("seller:promotion:write")
MAX_DAYS = 180
Cents = Annotated[int, Field(ge=1, le=100_000_000, strict=True)]


class CouponCreate(Input):
    code: CouponCode
    kind: Literal["percent", "amount"]
    value: Cents = Field(description="Phần trăm (1–90) hoặc số cent")
    min_order_cents: Annotated[int, Field(ge=0, le=100_000_000, strict=True)] = Field(
        default=0, description="Tính trên hàng của shop. Mã trừ thẳng tiền: phải lớn hơn `value`")
    max_discount_cents: Cents | None = None
    starts_at: AwareDatetime | None = Field(default=None, description="Trống = ngay bây giờ")
    ends_at: AwareDatetime
    max_redemptions: Annotated[int, Field(ge=1, le=100_000, strict=True)]

    @model_validator(mode="after")
    def _terms(self):
        if self.kind == "percent" and self.value > 90:
            raise ValueError("giảm tối đa 90%")
        if self.kind == "amount" and self.value >= self.min_order_cents:
            raise ValueError("đơn tối thiểu phải lớn hơn số tiền giảm")
        return self


class CouponOut(BaseModel):
    id: str
    code: str
    kind: Literal["percent", "amount"]
    value: int
    min_order_cents: int
    max_discount_cents: int | None
    starts_at: datetime
    ends_at: datetime
    max_redemptions: int
    redeemed_count: int
    status: Literal["SCHEDULED", "ACTIVE", "EXHAUSTED", "ENDED"]
    discount_cents: int = Field(description="Tổng tiền đã giảm, không tính đơn hủy")
    created_at: datetime


class CouponList(BaseModel):
    items: list[CouponOut]


def _out(c: Coupon, given: int = 0) -> CouponOut:
    now = datetime.now(timezone.utc)
    status = ("ENDED" if c.ends_at <= now else "EXHAUSTED" if c.redeemed_count >= c.max_redemptions
              else "SCHEDULED" if c.starts_at > now else "ACTIVE")
    return CouponOut(**{k: getattr(c, k) for k in CouponOut.model_fields if k not in ("status", "discount_cents")},
                     status=status, discount_cents=given)


@router.post("", response_model=CouponOut, status_code=201)
def create_coupon(body: CouponCreate, key: str = Depends(idempotency_key), principal: Principal = Depends(promote),
                  session: Session = Depends(db.session)):
    claim = claim_key(session, key, scope=f"coupon:{principal.seller_id}", request=body.model_dump(mode="json"))
    if claim.done:
        return claim.replay()
    now = datetime.now(timezone.utc)
    starts = max(body.starts_at or now, now)
    if not starts < body.ends_at <= starts + timedelta(days=MAX_DAYS):
        raise ProblemError(400, "INVALID_REQUEST", f"Hạn dùng phải sau lúc bắt đầu và không quá {MAX_DAYS} ngày",
                           errors=[{"field": "ends_at", "code": "OUT_OF_RANGE"}])
    values = body.model_dump() | {"id": f"cpn_{uuid.uuid4().hex}", "seller_id": principal.seller_id, "starts_at": starts,
                                  "actor": principal.actor.model_dump()}
    coupon = session.scalar(insert(Coupon).values(**values).on_conflict_do_nothing(index_elements=["code"]).returning(Coupon))
    if coupon is None:
        raise ProblemError(409, "COUPON_CODE_TAKEN", "Mã này đã có người dùng, chọn mã khác", errors=[{"field": "code", "code": "TAKEN"}])
    out = _out(coupon)
    save_response(session, claim, 201, out.model_dump(mode="json"))
    session.commit()
    return out


@router.get("", response_model=CouponList)
def list_coupons(limit: int = Query(default=50, ge=1, le=100), principal: Principal = Depends(promote),
                 session: Session = Depends(db.session)):
    given = (select(func.coalesce(func.sum(CouponRedemption.discount_cents), 0)).where(
        CouponRedemption.coupon_id == Coupon.id, CouponRedemption.released_at.is_(None)).scalar_subquery())
    rows = session.execute(select(Coupon, given).where(Coupon.seller_id == principal.seller_id)
                           .order_by(Coupon.created_at.desc(), Coupon.id).limit(limit))
    return CouponList(items=[_out(c, int(total)) for c, total in rows])


@router.post("/{coupon_id}:end", response_model=CouponOut)
def end_coupon(coupon_id: str, principal: Principal = Depends(promote), session: Session = Depends(db.session)):
    """Dừng mã ngay. Đơn đã đặt vẫn giữ giá đã giảm."""
    coupon = session.scalar(select(Coupon).where(Coupon.id == coupon_id, Coupon.seller_id == principal.seller_id).with_for_update())
    if coupon is None:
        raise not_found("mã giảm giá")
    now = datetime.now(timezone.utc)
    if coupon.ends_at > now:
        coupon.ends_at, coupon.starts_at = now, min(coupon.starts_at, now)
        session.commit()
    given = session.scalar(select(func.coalesce(func.sum(CouponRedemption.discount_cents), 0)).where(
        CouponRedemption.coupon_id == coupon_id, CouponRedemption.released_at.is_(None)))
    return _out(coupon, int(given))
