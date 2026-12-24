"""Sổ địa chỉ. Dữ liệu cá nhân: agent không đọc được, chỉ cart-order lấy lúc tạo đơn."""

import uuid
from typing import Annotated

from ecom_common.auth import Principal, require_service, require_user_actor
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from identity.db import get_session
from identity.models import Address

router = APIRouter(prefix="/v1", tags=["addresses"])
MAX_ADDRESSES = 10


def _text(low: int, high: int):
    return StringConstraints(strip_whitespace=True, min_length=low, max_length=high)


class AddressIn(BaseModel):
    """Cùng quy tắc với `Address` của cart-order, thêm nhãn do khách đặt."""

    model_config = ConfigDict(extra="forbid")

    label: Annotated[str, _text(1, 30)]
    full_name: Annotated[str, _text(2, 100)]
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{8,15}$")]
    line: Annotated[str, _text(5, 200)]
    province: Annotated[str, _text(2, 100)]
    is_default: bool = False


class AddressOut(AddressIn):
    model_config = ConfigDict(from_attributes=True)

    id: str


class AddressList(BaseModel):
    items: list[AddressOut]


def _own(session: Session, address_id: str, user_id: str) -> Address:
    row = session.get(Address, address_id)
    if row is None or row.user_id != user_id:
        raise not_found("địa chỉ")
    return row


def _clear_default(session: Session, user_id: str) -> None:
    session.execute(update(Address).where(Address.user_id == user_id, Address.is_default).values(is_default=False))


@router.get("/users/me/addresses", response_model=AddressList)
def list_addresses(principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    return AddressList(items=session.scalars(select(Address).where(Address.user_id == principal.user_id)
                                             .order_by(Address.is_default.desc(), Address.created_at)).all())


@router.post("/users/me/addresses", response_model=AddressOut, status_code=201)
def add_address(body: AddressIn, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(principal.user_id, 1))))
    count = session.scalar(select(func.count()).select_from(Address).where(Address.user_id == principal.user_id))
    if count >= MAX_ADDRESSES:
        raise ProblemError(409, "TOO_MANY_ADDRESSES", f"Tối đa {MAX_ADDRESSES} địa chỉ")
    values = body.model_dump() | {"is_default": body.is_default or count == 0}  # địa chỉ đầu tiên là mặc định
    if values["is_default"]:
        _clear_default(session, principal.user_id)
    row = Address(id=f"adr_{uuid.uuid4().hex}", user_id=principal.user_id, **values)
    session.add(row)
    session.commit()
    return row


@router.post("/users/me/addresses/{address_id}:make_default", response_model=AddressOut)
def make_default(address_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(principal.user_id, 1))))
    row = _own(session, address_id, principal.user_id)
    _clear_default(session, principal.user_id)
    session.refresh(row)
    row.is_default = True
    session.commit()
    return row


@router.delete("/users/me/addresses/{address_id}", status_code=204)
def delete_address(address_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(get_session)):
    session.delete(_own(session, address_id, principal.user_id))
    session.commit()
    return Response(status_code=204)


@router.get("/internal/users/{user_id}/addresses/{address_id}", response_model=AddressOut,
            dependencies=[Depends(require_service("svc-cart-order"))])
def internal_address(user_id: str, address_id: str, session: Session = Depends(get_session)):
    return _own(session, address_id, user_id)
