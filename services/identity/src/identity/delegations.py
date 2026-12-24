"""Ủy quyền cho agent (identity-and-auth 4.4, delegation-and-mandates 3.1)."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from ecom_common.auth import Principal, current_principal, require_scope, require_service, require_user_actor
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from identity.db import get_session
from identity.mandates import revoke_for_delegation
from identity.models import Delegation

router = APIRouter(prefix="/v1", tags=["delegations"])

AgentClient = Literal["agent-buyer"]
MAX_CENTS = 100_000  # trần 1.000 USD cho mỗi hạn mức
PURCHASE_MODE = 4
DEFAULT_LIFETIME = {PURCHASE_MODE: timedelta(hours=24)}
MAX_LIFETIME = {PURCHASE_MODE: timedelta(days=7)}
LIFETIME = timedelta(days=90)  # chế độ 1–3: từng hành động vẫn phải duyệt


class DelegationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: AgentClient = "agent-buyer"
    mode: int = Field(ge=1, le=4)
    max_order_cents: int | None = Field(default=None, gt=0, le=MAX_CENTS)
    max_total_cents: int | None = Field(default=None, gt=0, le=MAX_CENTS)
    expires_in_hours: int | None = Field(default=None, gt=0, le=24 * 90)

    @model_validator(mode="after")
    def _limits(self):
        limits = (self.max_order_cents, self.max_total_cents)
        if self.mode == PURCHASE_MODE:
            if None in limits:
                raise ValueError("chế độ 4 cần max_order_cents và max_total_cents")
            if self.max_order_cents > self.max_total_cents:
                raise ValueError("max_order_cents không được lớn hơn max_total_cents")
        elif limits != (None, None):
            raise ValueError("hạn mức chỉ dùng cho chế độ 4")
        return self


class DelegationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent: str = Field(validation_alias="agent_client")
    mode: int
    max_order_cents: int | None
    max_total_cents: int | None
    spent_cents: int
    expires_at: datetime
    created_at: datetime


class DelegationList(BaseModel):
    items: list[DelegationOut]


class ActiveDelegation(BaseModel):
    mode: int = Field(description="1 khi không có ủy quyền nào còn hiệu lực")
    delegation_id: str | None = None


def active(session: Session, user_id: str, agent: str, *, lock: bool = False) -> Delegation | None:
    stmt = select(Delegation).where(Delegation.user_id == user_id, Delegation.agent_client == agent,
                                    Delegation.revoked_at.is_(None), Delegation.expires_at > func.now())
    return session.scalar(stmt.with_for_update() if lock else stmt)


def _revoke(session: Session, delegation: Delegation, actor: str) -> None:
    """Thu hồi ủy quyền kéo theo mọi mandate của nó, trong cùng transaction (US-2.6 AC2)."""
    delegation.revoked_at = datetime.now(timezone.utc)
    revoke_for_delegation(session, delegation.id, actor)
    session.flush()


@router.post("/users/me/delegations", response_model=DelegationOut, status_code=201)
def create_delegation(body: DelegationCreate, principal: Principal = Depends(require_user_actor),
                      session: Session = Depends(get_session)):
    """Chọn chế độ. Thay hẳn lựa chọn cũ: hạn mức và mandate cũ không còn hiệu lực."""
    lifetime = timedelta(hours=body.expires_in_hours) if body.expires_in_hours else DEFAULT_LIFETIME.get(body.mode, LIFETIME)
    if lifetime > MAX_LIFETIME.get(body.mode, LIFETIME):
        raise ProblemError(400, "INVALID_REQUEST", "Chế độ mua trong hạn mức tối đa 7 ngày",
                           errors=[{"field": "expires_in_hours", "code": "TOO_LONG"}])
    # Hai lần đổi chế độ song song của cùng một người: xếp hàng
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(principal.user_id, 0))))
    for old in session.scalars(select(Delegation).where(
            Delegation.user_id == principal.user_id, Delegation.agent_client == body.agent,
            Delegation.revoked_at.is_(None)).with_for_update()):
        _revoke(session, old, principal.user_id)
    row = Delegation(id=f"del_{uuid.uuid4().hex}", user_id=principal.user_id, agent_client=body.agent, mode=body.mode,
                     max_order_cents=body.max_order_cents, max_total_cents=body.max_total_cents, spent_cents=0,
                     expires_at=datetime.now(timezone.utc) + lifetime)
    session.add(row)
    session.flush()
    session.refresh(row)
    session.commit()
    return row


@router.get("/users/me/delegations", response_model=DelegationList, dependencies=[Depends(require_scope("delegation:read"))])
def list_delegations(principal: Principal = Depends(current_principal), session: Session = Depends(get_session)):
    """Ủy quyền còn hiệu lực. Agent chỉ thấy ủy quyền dành cho chính nó."""
    stmt = select(Delegation).where(Delegation.user_id == principal.user_id, Delegation.revoked_at.is_(None),
                                    Delegation.expires_at > func.now())
    if principal.is_agent:
        stmt = stmt.where(Delegation.agent_client == principal.actor.id)
    return DelegationList(items=session.scalars(stmt).all())


@router.delete("/users/me/delegations/{delegation_id}", status_code=204)
def revoke_delegation(delegation_id: str, principal: Principal = Depends(require_user_actor),
                      session: Session = Depends(get_session)):
    row = session.scalar(select(Delegation).where(
        Delegation.id == delegation_id, Delegation.user_id == principal.user_id).with_for_update())
    if row is None:
        raise not_found("ủy quyền")
    if row.revoked_at is None:
        _revoke(session, row, principal.user_id)
    session.commit()
    return Response(status_code=204)


@router.get("/delegations/active", response_model=ActiveDelegation,
            dependencies=[Depends(require_service("svc-cart-order"))])
def get_active(user: str = Query(max_length=64), agent: str = Query(max_length=40), session: Session = Depends(get_session)):
    """Service nghiệp vụ hỏi trước khi cho agent làm (`ecom_common.delegation`)."""
    row = active(session, user, agent)
    return ActiveDelegation(mode=row.mode, delegation_id=row.id) if row else ActiveDelegation(mode=1)
