"""Xác minh JWT và lấy danh tính người gọi (docs/design/identity-and-auth.md mục 4.5).

Khung rỗng logic ở GĐ1 — cài đặt khi service `identity` (Keycloak) xong. Quy tắc:
danh tính **chỉ** lấy từ JWT đã xác minh (`sub`, `azp`), không bao giờ từ body.
"""

from pydantic import BaseModel, Field


class Actor(BaseModel):
    type: str  # "user" | "agent"
    id: str
    on_behalf_of: str | None = None


class Principal(BaseModel):
    user_id: str
    roles: list[str] = Field(default_factory=list)
    seller_id: str | None = None
    actor: Actor
    scopes: list[str] = Field(default_factory=list)


_NOT_READY = "ecom_common.auth chưa cài đặt — chờ service identity (lát 0)"


def current_principal() -> Principal:
    """FastAPI dependency: xác minh chữ ký qua JWKS, kiểm `iss`, `aud`, `exp`."""
    raise NotImplementedError(_NOT_READY)


def require_role(*roles: str):
    raise NotImplementedError(_NOT_READY)


def require_scope(*scopes: str):
    raise NotImplementedError(_NOT_READY)


def require_delegation(min_mode: int):
    raise NotImplementedError(_NOT_READY)
