"""API trả hàng cho khách, người bán và ops (design doc returns 4.5)."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from ecom_common.auth import Principal, require_role, require_seller, require_user_actor
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from cart_order import returns
from cart_order.db import db
from cart_order.models import Order, Return
from cart_order.orders import actor_of, lock_order
from cart_order.schemas import MAX_LINES, Input, Quantity, VariantId

router = APIRouter(prefix="/v1", tags=["returns"])
read = require_seller("order:read")
own_hands = require_seller()
ops = require_role("ops", "admin")
Kind = Literal["RETURN", "REFUND_ONLY"]
Reason = Literal["wrong_item", "defective", "not_as_described", "missing_parts", "changed_mind"]
Status = Literal["REQUESTED", "APPROVED", "SENT", "REJECTED", "ESCALATED", "REFUNDING", "REFUNDED", "CLOSED", "CANCELLED"]
Condition = Literal["resellable", "damaged"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class ReturnLine(Input):
    variant_id: VariantId
    quantity: Quantity


class ReturnCreate(Input):
    items: list[ReturnLine] = Field(min_length=1, max_length=MAX_LINES)
    kind: Kind = Field(default="RETURN", description="REFUND_ONLY: hoàn tiền, không gửi hàng lại")
    reason: Reason
    note: Note = ""


class RejectRequest(Input):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)] = Field(description="Lý do, khách sẽ thấy")


class ReceiveRequest(Input):
    condition: Condition = Field(description="resellable: cộng lại kho; damaged: không cộng")


class ResolveRequest(Input):
    refund: bool
    condition: Condition | None = Field(default=None, description="Trống: không cộng kho")


class ReturnItemOut(BaseModel):
    variant_id: str
    product_id: str
    title: str
    thumbnail_url: str | None
    quantity: int
    refund_cents: int


class ReturnOut(BaseModel):
    id: str
    order_id: str
    kind: Kind
    reason: Reason
    note: str | None = Field(description="null khi người gọi là agent")
    seller_note: str | None
    status: Status
    condition: Condition | None
    refund_cents: int
    currency: str
    items: list[ReturnItemOut]
    deadline_at: datetime | None = Field(description="Hạn của bước hiện tại")
    created_at: datetime
    updated_at: datetime


class ReturnList(BaseModel):
    items: list[ReturnOut]
    next_page_token: str | None = None


def _out(r: Return, principal: Principal) -> ReturnOut:
    lines = {i["variant_id"]: i for i in r.order.items_snapshot}
    return ReturnOut(
        **{k: getattr(r, k) for k in ("id", "order_id", "kind", "reason", "seller_note", "status", "condition", "refund_cents", "deadline_at",
                                      "created_at", "updated_at")},
        note=None if principal.is_agent else r.note, currency=r.order.currency,
        items=[ReturnItemOut(variant_id=i.variant_id, quantity=i.quantity, refund_cents=i.refund_cents,
                             **{k: lines[i.variant_id][k] for k in ("product_id", "title", "thumbnail_url")}) for i in r.items])


def _list(session: Session, principal: Principal, where: list, page_size: int, page_token: str | None) -> ReturnList:
    stmt, key = select(Return).where(*where), (Return.created_at, Return.id)
    if (after := decode_token(page_token, 2)) is not None:
        try:
            stmt = stmt.where(tuple_(*key) < tuple_(datetime.fromisoformat(after[0]), after[1]))
        except (TypeError, ValueError):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ") from None
    rows = session.scalars(stmt.order_by(*(c.desc() for c in key)).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(page[-1].created_at.isoformat(), page[-1].id) if len(rows) > page_size else None
    return ReturnList(items=[_out(r, principal) for r in page], next_page_token=token)


def _act(session: Session, principal: Principal, key: str, return_id: str, owned: Callable[[Return], bool], action: str,
         change: Callable[[Return], None], background: BackgroundTasks, body: dict | None = None) -> ReturnOut:
    """Khung chung: khóa yêu cầu, kiểm chủ, đổi trạng thái, lưu kết quả theo Idempotency-Key."""
    found = session.get(Return, return_id)
    if found is None or not owned(found):
        raise not_found("yêu cầu trả hàng")
    claim = claim_key(session, key, scope=f"return:{principal.user_id}", request={"id": return_id, "action": action, **(body or {})})
    if claim.done:
        return claim.replay()
    ret = returns.lock_return(session, return_id)
    change(ret)
    session.flush()
    out = _out(ret, principal)
    save_response(session, claim, 200, out.model_dump(mode="json"))
    session.commit()
    if out.status == "REFUNDING":
        background.add_task(returns.settle_return, return_id)  # lỗi thì job settle-returns làm tiếp
    return out


@router.post("/orders/{order_id}/returns", response_model=ReturnOut, status_code=201)
def create_return(order_id: str, body: ReturnCreate, key: str = Depends(idempotency_key),
                  principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    wanted = {i.variant_id: i.quantity for i in body.items}
    if len(wanted) != len(body.items):
        raise ProblemError(400, "INVALID_REQUEST", "Mỗi sản phẩm chỉ ghi một dòng", errors=[{"field": "items", "code": "DUPLICATE"}])
    found = session.get(Order, order_id)
    if found is None or found.user_id != principal.user_id:
        raise not_found("đơn hàng")
    claim = claim_key(session, key, scope=f"return:{principal.user_id}", request={"order_id": order_id, **body.model_dump()})
    if claim.done:
        return claim.replay()
    order = lock_order(session, order_id)
    ret = returns.request(session, order, wanted, kind=body.kind, reason=body.reason, note=body.note, actor=actor_of(principal))
    out = _out(ret, principal)
    save_response(session, claim, 201, out.model_dump(mode="json"))
    session.commit()
    return out


@router.get("/returns", response_model=ReturnList)
def my_returns(order_id: str | None = None, page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
               principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    where = [Return.user_id == principal.user_id, *([Return.order_id == order_id] if order_id else [])]
    return _list(session, principal, where, page_size, page_token)


def _buyer_action(name: str, to: str, doc: str) -> None:
    def endpoint(return_id: str, background: BackgroundTasks, key: str = Depends(idempotency_key),
                 principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
        def change(ret: Return) -> None:
            if name == "escalate" and (ret.status != "REJECTED" or ret.deadline_at < returns._now()):
                raise ProblemError(409, "NOT_ESCALATABLE", "Chỉ khiếu nại được yêu cầu vừa bị từ chối, trong hạn")
            returns.move(session, ret, to, actor_of(principal))

        return _act(session, principal, key, return_id, lambda r: r.user_id == principal.user_id, name, change, background)

    endpoint.__doc__ = doc
    endpoint.__name__ = f"{name}_return"
    router.post(f"/returns/{{return_id}}:{name}", response_model=ReturnOut)(endpoint)


_buyer_action("cancel", "CANCELLED", "Khách rút lại, trước khi gửi hàng.")
_buyer_action("send", "SENT", "Khách báo đã gửi hàng lại.")
_buyer_action("escalate", "ESCALATED", "Khách không đồng ý bị từ chối: chuyển cho sàn xử lý.")


@router.get("/seller/returns", response_model=ReturnList)
def seller_returns(status: Status | None = None, page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                   principal: Principal = Depends(read), session: Session = Depends(db.session)):
    where = [Return.seller_id == principal.seller_id, *([Return.status == status] if status else [])]
    return _list(session, principal, where, page_size, page_token)


def _shop(principal: Principal) -> Callable[[Return], bool]:
    return lambda r: r.seller_id == principal.seller_id


@router.post("/seller/returns/{return_id}:approve", response_model=ReturnOut)
def approve_return(return_id: str, background: BackgroundTasks, key: str = Depends(idempotency_key),
                   principal: Principal = Depends(own_hands), session: Session = Depends(db.session)):
    return _act(session, principal, key, return_id, _shop(principal), "approve",
                lambda r: returns.approve(session, r, actor_of(principal)), background)


@router.post("/seller/returns/{return_id}:reject", response_model=ReturnOut)
def reject_return(return_id: str, body: RejectRequest, background: BackgroundTasks, key: str = Depends(idempotency_key),
                  principal: Principal = Depends(own_hands), session: Session = Depends(db.session)):
    def change(ret: Return) -> None:
        returns.move(session, ret, "REJECTED", actor_of(principal))
        ret.seller_note = body.note

    return _act(session, principal, key, return_id, _shop(principal), "reject", change, background, body.model_dump())


@router.post("/seller/returns/{return_id}:receive", response_model=ReturnOut)
def receive_return(return_id: str, body: ReceiveRequest, background: BackgroundTasks, key: str = Depends(idempotency_key),
                   principal: Principal = Depends(own_hands), session: Session = Depends(db.session)):
    """Shop đã nhận lại hàng: hoàn tiền cho khách (US-3.15 AC2)."""
    return _act(session, principal, key, return_id, _shop(principal), "receive",
                lambda r: returns.receive(session, r, actor_of(principal), body.condition), background, body.model_dump())


@router.post("/seller/returns/{return_id}:dispute", response_model=ReturnOut)
def dispute_return(return_id: str, body: RejectRequest, background: BackgroundTasks, key: str = Depends(idempotency_key),
                   principal: Principal = Depends(own_hands), session: Session = Depends(db.session)):
    """Hàng nhận lại không đúng: chuyển cho sàn xử lý, chưa hoàn tiền."""
    def change(ret: Return) -> None:
        if ret.status != "SENT":
            raise ProblemError(409, "INVALID_TRANSITION", f"Yêu cầu trả đang ở trạng thái {ret.status}")
        returns.move(session, ret, "ESCALATED", actor_of(principal))
        ret.seller_note = body.note

    return _act(session, principal, key, return_id, _shop(principal), "dispute", change, background, body.model_dump())


@router.get("/internal/returns", response_model=ReturnList)
def ops_returns(status: Status = "ESCALATED", page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                principal: Principal = Depends(ops), session: Session = Depends(db.session)):
    return _list(session, principal, [Return.status == status], page_size, page_token)


@router.post("/internal/returns/{return_id}:resolve", response_model=ReturnOut)
def resolve_return(return_id: str, body: ResolveRequest, background: BackgroundTasks, key: str = Depends(idempotency_key),
                   principal: Principal = Depends(ops), session: Session = Depends(db.session)):
    """Sàn phân xử khiếu nại. Giao diện ở lát 4."""
    def change(ret: Return) -> None:
        if ret.status != "ESCALATED":
            raise ProblemError(409, "INVALID_TRANSITION", f"Yêu cầu trả đang ở trạng thái {ret.status}")
        if body.refund:
            returns.refund_after(session, ret, actor_of(principal), body.condition)
        else:
            returns.move(session, ret, "CLOSED", actor_of(principal))

    return _act(session, principal, key, return_id, lambda _: True, "resolve", change, background, body.model_dump())
