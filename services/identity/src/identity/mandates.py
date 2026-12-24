"""Mandate: khách đã đồng ý cái gì, cho đơn nào (delegation-and-mandates mục 4).

Thứ tự khóa luôn là ủy quyền trước, mandate sau: thu hồi và `:authorize` chạy song song không deadlock.
"""

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from ecom_common.auth import Principal, current_principal, require_scope, require_service, require_user_actor
from ecom_common.mandates import cart_hash
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Response
from prometheus_client import Counter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from identity.db import get_session
from identity.models import Address, Delegation, Mandate, MandateEvent
from identity.settings import get_settings

router = APIRouter(prefix="/v1", tags=["mandates"])

LIVE = ("PENDING_APPROVAL", "APPROVED")
PROPOSAL_LIFETIME = timedelta(minutes=10)  # như pending_actions của agent
APPROVED_CART_LIFETIME = timedelta(hours=24)
MANDATES = Counter("mandates_total", "Mandate theo trạng thái đi qua", ["kind", "status"])
DENIED = Counter("mandate_authorize_denied_total", ":authorize bị từ chối theo lý do", ["reason"])
Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Status = Literal["PENDING_APPROVAL", "APPROVED", "USED", "REJECTED", "EXPIRED", "REVOKED"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Constraints(Input):
    """Phiên bản 1. Chế độ 4 ở lát 2 chỉ hỗ trợ COD."""

    version: Literal[1] = 1
    max_orders: int = Field(default=1, ge=1, le=10)
    max_order_cents: int = Field(gt=0, le=100_000)
    max_total_cents: int = Field(gt=0, le=100_000)
    category_ids: list[Id] | None = Field(default=None, min_length=1, max_length=20)
    product_ids: list[Id] | None = Field(default=None, min_length=1, max_length=20)
    payment_methods: list[Literal["cod"]] = Field(default=["cod"], min_length=1, max_length=1)
    ship_to_address_id: Id


class CartItem(Input):
    variant_id: Id
    product_id: Id
    title: str = Field(max_length=500)
    unit_price_cents: int = Field(ge=0)
    quantity: int = Field(ge=1, le=10)
    category_ids: list[Id] = Field(default=[], max_length=20, description="Danh mục của món, từ gốc tới lá")


class OpenMandateCreate(Input):
    constraints: Constraints


class CartProposal(Input):
    items: list[CartItem] = Field(min_length=1, max_length=50)


class AuthorizeRequest(Input):
    """Người gọi là service account nên khách và agent phải nêu rõ, lấy từ token agent mà cart-order nhận."""

    order_id: Id
    user_id: str = Field(max_length=64)
    agent: str = Field(max_length=40)
    items: list[CartItem] = Field(min_length=1, max_length=50)
    payment_method: str


class VerifyCartRequest(Input):
    user_id: str = Field(max_length=64)
    items: list[CartItem] = Field(min_length=1, max_length=50)


class ReleaseRequest(Input):
    user_id: str = Field(max_length=64)
    reason: str = Field(max_length=60, pattern=r"^[A-Z_]+$")


class MandateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: Literal["open", "closed"]
    status: Status
    parent_id: str | None
    constraints: Constraints | None
    cart_snapshot: list[CartItem] | None
    cart_hash: str | None
    total_cents: int | None
    order_id: str | None
    used_orders: int
    used_cents: int
    approved_at: datetime | None
    expires_at: datetime
    created_at: datetime


class MandateList(BaseModel):
    items: list[MandateOut]


class ShipTo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    phone: str
    line: str
    province: str


class Authorized(BaseModel):
    """Địa chỉ đi thẳng từ identity sang cart-order; agent không thấy và không chọn được (A6)."""

    mandate_id: str
    address: ShipTo


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _mac(m: Mandate) -> str:
    content = [m.id, m.user_id, m.delegation_id, m.kind, m.parent_id, m.constraints, m.cart_hash, m.total_cents, m.order_id]
    return hmac.new(get_settings().mandate_secret.encode(), json.dumps(content, sort_keys=True).encode(),
                    hashlib.sha256).hexdigest()


def _move(session: Session, m: Mandate, status: str, actor: str, reason: str | None = None) -> None:
    m.status = status
    session.add(MandateEvent(mandate_id=m.id, status=status, reason=reason, actor=actor))
    MANDATES.labels(m.kind, status).inc()


def _create(session: Session, actor: str, status: str, **values) -> Mandate:
    m = Mandate(id=f"mnd_{uuid.uuid4().hex}", status=status, used_orders=0, used_cents=0, **values)
    m.server_mac = _mac(m)
    session.add(m)
    session.flush()
    _move(session, m, status, actor)
    return m


def _lock(session: Session, mandate_id: str, user_id: str) -> tuple[Delegation | None, Mandate]:
    """Khóa ủy quyền rồi mandate. Mandate quá hạn được chuyển `EXPIRED` ngay tại đây."""
    delegation_id = session.scalar(select(Mandate.delegation_id).where(Mandate.id == mandate_id, Mandate.user_id == user_id))
    delegation = session.scalar(select(Delegation).where(Delegation.id == delegation_id).with_for_update()) if delegation_id else None
    m = session.scalar(select(Mandate).where(Mandate.id == mandate_id, Mandate.user_id == user_id).with_for_update()
                       .execution_options(populate_existing=True))
    if m is None:
        raise not_found("mandate")
    if not hmac.compare_digest(m.server_mac, _mac(m)):
        raise ProblemError(409, "MANDATE_TAMPERED", "Mandate không còn nguyên vẹn, vui lòng tạo lại")
    if m.status in LIVE and m.expires_at <= _now():
        _move(session, m, "EXPIRED", "system")
    return delegation, m


def _lock_order(session: Session, order_id: str) -> None:
    """`:authorize` và `:release` của cùng một đơn phải nối đuôi nhau, kể cả khi đơn chưa có mandate nào."""
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(order_id, 2))))


def _usable(delegation: Delegation | None, min_mode: int) -> bool:
    return (delegation is not None and delegation.revoked_at is None and delegation.expires_at > _now()
            and delegation.mode >= min_mode)


def _active(session: Session, principal: Principal, agent: str, min_mode: int) -> Delegation:
    row = session.scalar(select(Delegation).where(
        Delegation.user_id == principal.user_id, Delegation.agent_client == agent,
        Delegation.revoked_at.is_(None)).with_for_update())
    if not _usable(row, min_mode):
        raise ProblemError(403, "DELEGATION_MODE", f"Cần bật chế độ {min_mode} trước")
    return row


def revoke_for_delegation(session: Session, delegation_id: str, actor: str) -> None:
    for m in session.scalars(select(Mandate).where(Mandate.delegation_id == delegation_id, Mandate.status.in_(LIVE)).with_for_update()):
        _move(session, m, "REVOKED", actor, "DELEGATION_REVOKED")


@router.post("/mandates/open", response_model=MandateOut, status_code=201)
def create_open(body: OpenMandateCreate, principal: Principal = Depends(require_user_actor),
                session: Session = Depends(get_session)):
    """Khách soạn hạn mức cho chế độ 4; chưa có hiệu lực tới khi bấm duyệt."""
    delegation = _active(session, principal, "agent-buyer", 4)
    address = session.get(Address, body.constraints.ship_to_address_id)
    if address is None or address.user_id != principal.user_id:
        raise not_found("địa chỉ")
    m = _create(session, principal.user_id, "PENDING_APPROVAL", user_id=principal.user_id, delegation_id=delegation.id,
                kind="open", constraints=body.constraints.model_dump(), expires_at=delegation.expires_at)
    session.commit()
    return m


@router.post("/mandates/cart", response_model=MandateOut, status_code=201,
             dependencies=[Depends(require_scope("mandate:propose"))])
def propose_cart(body: CartProposal, principal: Principal = Depends(current_principal), session: Session = Depends(get_session)):
    """Agent đề xuất cả giỏ để khách duyệt một lần (chế độ 3)."""
    if not principal.is_agent:
        raise ProblemError(403, "AGENT_TOKEN_REQUIRED", "Endpoint này dành cho agent")
    delegation = _active(session, principal, principal.actor.id, 3)
    items = [i.model_dump() for i in body.items]
    # Đề xuất mới thay đề xuất cũ, để không có hai giỏ cùng "đã duyệt"
    for old in session.scalars(select(Mandate).where(
            Mandate.delegation_id == delegation.id, Mandate.kind == "closed", Mandate.order_id.is_(None),
            Mandate.status.in_(LIVE)).with_for_update()):
        _move(session, old, "REVOKED", principal.actor.id, "SUPERSEDED")
    m = _create(session, principal.actor.id, "PENDING_APPROVAL", user_id=principal.user_id, delegation_id=delegation.id,
                kind="closed", cart_snapshot=items, cart_hash=cart_hash(items),
                total_cents=sum(i["unit_price_cents"] * i["quantity"] for i in items), expires_at=_now() + PROPOSAL_LIFETIME)
    session.commit()
    return m


def _decide(session: Session, mandate_id: str, principal: Principal, status: str) -> Mandate:
    delegation, m = _lock(session, mandate_id, principal.user_id)
    if m.status == status:
        session.commit()
        return m  # bấm hai lần
    if m.status != "PENDING_APPROVAL":
        session.commit()  # giữ lại việc vừa chuyển EXPIRED
        raise ProblemError(409, "MANDATE_NOT_PENDING", f"Mandate đang ở trạng thái {m.status}")
    if status == "APPROVED":
        if not _usable(delegation, 4 if m.kind == "open" else 3):
            raise ProblemError(403, "DELEGATION_MODE", "Chế độ của trợ lý đã đổi, hãy tạo lại")
        m.approved_at = _now()
        if m.kind == "open":
            # Một hạn mức có hiệu lực tại một thời điểm: khách và agent luôn nói về cùng một phiếu
            for old in session.scalars(select(Mandate).where(
                    Mandate.delegation_id == delegation.id, Mandate.kind == "open", Mandate.status == "APPROVED").with_for_update()):
                _move(session, old, "REVOKED", principal.user_id, "SUPERSEDED")
        else:
            m.expires_at = min(m.approved_at + APPROVED_CART_LIFETIME, delegation.expires_at)
    _move(session, m, status, principal.user_id)
    session.commit()
    return m


@router.post("/mandates/{mandate_id}:approve", response_model=MandateOut)
def approve(mandate_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    """Chỉ phiên của khách: token agent bị từ chối (A3)."""
    return _decide(session, mandate_id, principal, "APPROVED")


@router.post("/mandates/{mandate_id}:reject", response_model=MandateOut)
def reject(mandate_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    return _decide(session, mandate_id, principal, "REJECTED")


def _violations(m: Mandate, delegation: Delegation, body: AuthorizeRequest, total: int) -> list[str]:
    c = Constraints(**m.constraints)
    checks = {
        "ORDER_LIMIT": total > min(c.max_order_cents, delegation.max_order_cents),
        "TOTAL_LIMIT": (m.used_cents + total > c.max_total_cents
                        or delegation.spent_cents + total > delegation.max_total_cents),
        "CATEGORY": c.category_ids is not None and any(not set(c.category_ids) & set(i.category_ids) for i in body.items),
        "PRODUCT": c.product_ids is not None and any(i.product_id not in c.product_ids for i in body.items),
        "PAYMENT_METHOD": body.payment_method not in c.payment_methods,
    }
    return [code for code, broken in checks.items() if broken]


REASONS = {
    "ORDER_LIMIT": "tổng đơn vượt hạn mức mỗi đơn", "TOTAL_LIMIT": "vượt tổng hạn mức",
    "CATEGORY": "có món ngoài danh mục cho phép", "PRODUCT": "có món ngoài danh sách cho phép",
    "PAYMENT_METHOD": "phương thức thanh toán không được phép",
}


@router.post("/mandates/{mandate_id}:authorize", response_model=Authorized,
             dependencies=[Depends(require_service("svc-cart-order"))])
def authorize(mandate_id: str, body: AuthorizeRequest, session: Session = Depends(get_session)):
    """Kiểm giỏ với mandate mở, tạo mandate đóng cho đơn và trừ hạn mức, tất cả trong một transaction.

    Gọi lại với cùng `order_id` trả lại mandate đóng cũ, không trừ lần hai.
    """
    _lock_order(session, body.order_id)
    delegation, m = _lock(session, mandate_id, body.user_id)
    items = [i.model_dump() for i in body.items]
    digest, total = cart_hash(items), sum(i.unit_price_cents * i.quantity for i in body.items)
    address = session.get(Address, m.constraints["ship_to_address_id"]) if m.kind == "open" else None
    existing = session.scalar(select(Mandate).where(Mandate.order_id == body.order_id))
    if existing and address:
        if existing.status == "USED" and (existing.parent_id, existing.cart_hash) == (m.id, digest):
            return Authorized(mandate_id=existing.id, address=ShipTo.model_validate(address))
    if existing:
        raise ProblemError(409, "ORDER_ALREADY_DECIDED", "Đơn này đã được xử lý với mandate khác hoặc đã hủy")
    if m.kind != "open" or m.status != "APPROVED":
        session.commit()
        code = "MANDATE_USED" if m.status == "USED" else "MANDATE_NOT_ACTIVE"
        DENIED.labels(code).inc()
        raise ProblemError(403, code, f"Mandate không dùng được (đang {m.status})")
    if not _usable(delegation, 4) or delegation.agent_client != body.agent:
        DENIED.labels("DELEGATION_MODE").inc()
        raise ProblemError(403, "DELEGATION_MODE", "Trợ lý không còn quyền tự đặt đơn")
    if address is None or address.user_id != body.user_id:
        DENIED.labels("ADDRESS_GONE").inc()
        raise ProblemError(409, "ADDRESS_GONE", "Địa chỉ giao hàng trong hạn mức không còn, hãy tạo hạn mức mới")
    if broken := _violations(m, delegation, body, total):
        for code in broken:
            DENIED.labels(code).inc()
        raise ProblemError(403, "MANDATE_VIOLATED", "Đơn không khớp mandate: " + "; ".join(REASONS[c] for c in broken),
                           errors=[{"field": "mandate", "code": c} for c in broken])
    closed = _create(session, body.agent, "USED", user_id=body.user_id, delegation_id=delegation.id, kind="closed",
                     parent_id=m.id, cart_snapshot=items, cart_hash=digest, total_cents=total, order_id=body.order_id,
                     expires_at=m.expires_at)
    m.used_orders += 1
    m.used_cents += total
    delegation.spent_cents += total
    if m.used_orders >= m.constraints["max_orders"]:
        _move(session, m, "USED", body.agent)
    session.commit()
    return Authorized(mandate_id=closed.id, address=ShipTo.model_validate(address))


@router.post("/mandates/{mandate_id}:verify-cart", status_code=204, dependencies=[Depends(require_service("svc-cart-order"))])
def verify_cart(mandate_id: str, body: VerifyCartRequest, session: Session = Depends(get_session)):
    """Chế độ 3: khách tự thanh toán giỏ trợ lý đã chọn. Món, số lượng hay giá đổi sau lúc duyệt thì phải duyệt lại."""
    _, m = _lock(session, mandate_id, body.user_id)
    status, digest = m.status, m.cart_hash
    kind = m.kind
    session.commit()
    if kind != "closed" or status != "APPROVED":
        raise ProblemError(409, "MANDATE_NOT_ACTIVE", "Giỏ này chưa được duyệt hoặc đã hết hạn, hãy duyệt lại")
    if cart_hash([i.model_dump() for i in body.items]) != digest:
        raise ProblemError(409, "MANDATE_CART_CHANGED", "Giỏ hoặc giá đã đổi so với lúc bạn duyệt, hãy xem và duyệt lại")
    return Response(status_code=204)


@router.post("/mandates/by-order/{order_id}:release", status_code=204,
             dependencies=[Depends(require_service("svc-cart-order"))])
def release(order_id: Id, body: ReleaseRequest, session: Session = Depends(get_session)):
    """Đơn không thành: trả lại hạn mức, mandate mở dùng lại được nếu còn hạn (US-2.5 AC4). Gọi lại an toàn."""
    _lock_order(session, order_id)
    found = session.scalar(select(Mandate.id).where(Mandate.order_id == order_id, Mandate.user_id == body.user_id))
    if found is None:
        # `:authorize` có thể còn trên đường: chiếm chỗ của đơn để nó tới sau thì bị từ chối
        _create(session, "svc-cart-order", "REJECTED", user_id=body.user_id, kind="closed", order_id=order_id, expires_at=_now())
        session.commit()
        return Response(status_code=204)
    delegation, closed = _lock(session, found, body.user_id)
    if closed.status == "USED":
        _move(session, closed, "REJECTED", "svc-cart-order", body.reason)
        parent = session.scalar(select(Mandate).where(Mandate.id == closed.parent_id).with_for_update())
        parent.used_orders -= 1
        parent.used_cents -= closed.total_cents
        delegation.spent_cents -= closed.total_cents
        if parent.status == "USED":
            alive = _usable(delegation, 4) and parent.expires_at > _now()
            _move(session, parent, "APPROVED" if alive else "REVOKED" if delegation.revoked_at else "EXPIRED",
                  "svc-cart-order", "ORDER_NOT_PLACED")
    session.commit()
    return Response(status_code=204)


@router.get("/users/me/mandates", response_model=MandateList, dependencies=[Depends(require_scope("delegation:read"))])
def list_mandates(principal: Principal = Depends(current_principal), session: Session = Depends(get_session)):
    rows = session.scalars(select(Mandate).where(Mandate.user_id == principal.user_id, Mandate.delegation_id.is_not(None))
                           .order_by(Mandate.created_at.desc()).limit(50)).all()
    out = [MandateOut.model_validate(m) for m in rows]
    for m in out:
        if m.status in LIVE and m.expires_at <= _now():
            m.status = "EXPIRED"
    return MandateList(items=out)


@router.delete("/users/me/mandates/{mandate_id}", status_code=204)
def revoke_mandate(mandate_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    _, m = _lock(session, mandate_id, principal.user_id)
    if m.status in LIVE:
        _move(session, m, "REVOKED", principal.user_id, "USER_REVOKED")
    session.commit()
    return Response(status_code=204)
