"""Đồng ý theo mục đích (DATA_PRIVACY mục 2). `personalization` vẫn nằm trong hồ sơ (lát 1)."""

from typing import Literal

from ecom_common.auth import Principal, current_principal, require_scope, require_user_actor
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from identity.db import get_session
from identity.models import Consent

router = APIRouter(prefix="/v1/users/me", tags=["consents"])


class Consents(BaseModel):
    """Chưa trả lời = chưa đồng ý."""

    agent_memory: bool = False


class ConsentPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: Literal["agent_memory"]
    granted: bool


def _read(session: Session, user_id: str) -> Consents:
    rows = session.execute(select(Consent.purpose, Consent.granted).where(Consent.user_id == user_id))
    return Consents(**dict(rows.tuples().all()))


@router.get("/consents", response_model=Consents, dependencies=[Depends(require_scope("delegation:read"))])
def get_consents(principal: Principal = Depends(current_principal), session: Session = Depends(get_session)):
    return _read(session, principal.user_id)


@router.put("/consents", response_model=Consents)
def put_consent(body: ConsentPut, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    values = {"granted": body.granted, "updated_at": func.now()}
    session.execute(insert(Consent).values(user_id=principal.user_id, purpose=body.purpose, **values)
                    .on_conflict_do_update(index_elements=["user_id", "purpose"], set_=values))
    session.commit()
    return _read(session, principal.user_id)
