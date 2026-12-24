"""/v1/users/me — hồ sơ của chính người gọi (identity-and-auth mục 4.4).

Danh tính chỉ từ JWT (`sub`). Token của agent/service bị từ chối: hồ sơ là dữ liệu cá
nhân, chưa có scope nào cho agent đọc nó.
"""

from datetime import datetime
from typing import Literal

from ecom_common.auth import Principal, require_user_actor
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from identity.db import get_session
from identity.models import User

router = APIRouter(prefix="/v1/users", tags=["users"])

# Số điện thoại: chữ số, có thể có + đầu (E.164 tối đa 15 chữ số)
_PHONE_PATTERN = r"^\+?[0-9]{8,15}$"


class UserProfile(BaseModel):
    user_id: str
    username: str | None
    email: str | None
    name: str | None
    display_name: str | None
    phone: str | None
    locale: str
    personalization: bool
    roles: list[str]
    seller_id: str | None
    created_at: datetime
    updated_at: datetime


class UserProfilePatch(BaseModel):
    """Chỉ trường có mặt trong body mới được đổi; gửi `null` để xoá giá trị."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, pattern=_PHONE_PATTERN)
    locale: Literal["vi", "en"] | None = None
    personalization: bool | None = None


def _ensure_user(session: Session, user_id: str) -> User:
    """Tạo dòng lần đầu user gọi (sau khi đăng ký trên Keycloak). Gọi lặp lại an toàn."""
    session.execute(insert(User).values(user_id=user_id).on_conflict_do_nothing())
    return session.get(User, user_id, populate_existing=True)


def _to_profile(user: User, principal: Principal) -> UserProfile:
    return UserProfile(
        user_id=user.user_id,
        username=principal.username,
        email=principal.email,
        name=principal.name,
        display_name=user.display_name,
        phone=user.phone,
        locale=user.locale,
        personalization=user.personalization,
        roles=[r for r in principal.roles if r in ("buyer", "seller", "ops", "admin")],
        seller_id=principal.seller_id,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.get("/me", response_model=UserProfile)
def get_me(
    principal: Principal = Depends(require_user_actor),
    session: Session = Depends(get_session),
) -> UserProfile:
    user = _ensure_user(session, principal.user_id)
    session.commit()
    return _to_profile(user, principal)


@router.patch("/me", response_model=UserProfile)
def patch_me(
    body: UserProfilePatch,
    principal: Principal = Depends(require_user_actor),
    session: Session = Depends(get_session),
) -> UserProfile:
    user = _ensure_user(session, principal.user_id)
    changes = body.model_dump(exclude_unset=True)
    for required in ("locale", "personalization"):
        if changes.get(required, "") is None:
            changes.pop(required)
    if changes:
        for field, value in changes.items():
            setattr(user, field, value)
        user.updated_at = session.scalar(select(func.now()))
    session.commit()
    return _to_profile(user, principal)
