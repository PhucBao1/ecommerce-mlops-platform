"""Xác minh JWT và lấy danh tính người gọi (docs/design/identity-and-auth.md mục 4.5).

Quy tắc: danh tính **chỉ** lấy từ JWT đã xác minh (`sub`, `azp`), không bao giờ từ body.

    from ecom_common.auth import Principal, current_principal, require_role, require_scope

    @app.post("/v1/carts/me/items", dependencies=[Depends(require_scope("cart:write"))])
    def add_item(body: AddItem, principal: Principal = Depends(current_principal)):
        cart = carts.get(principal.user_id)          # không đọc customer_id trong body

    install_auth_error_handler(app)   # lỗi 401/403 theo định dạng API_GUIDELINES mục 4

Env: `OIDC_ISSUER` (mặc định http://auth.localhost/realms/ecom), `OIDC_AUDIENCE` (client id
của chính service, ví dụ `cart-order`), `OIDC_JWKS_URL` (tuỳ chọn, mặc định suy từ issuer).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

AGENT_CLIENT_PREFIX = "agent-"
SERVICE_CLIENT_PREFIX = "svc-"


class Actor(BaseModel):
    type: str  # "user" | "agent" | "service"
    id: str
    on_behalf_of: str | None = None


class Principal(BaseModel):
    user_id: str
    roles: list[str] = Field(default_factory=list)
    seller_id: str | None = None
    actor: Actor
    scopes: list[str] = Field(default_factory=list)
    # PII từ token (Keycloak giữ bản gốc) — chỉ service sở hữu hồ sơ (identity) dùng;
    # không log, không đưa vào event (DATA_PRIVACY mục 3)
    email: str | None = Field(default=None, repr=False)
    name: str | None = Field(default=None, repr=False)
    username: str | None = Field(default=None, repr=False)

    @property
    def is_agent(self) -> bool:
        return self.actor.type == "agent"


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    oidc_issuer: str = "http://auth.localhost/realms/ecom"
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    oidc_algorithms: list[str] = ["RS256"]
    # Lệch đồng hồ cho phép khi kiểm exp/iat (giây)
    oidc_leeway_seconds: int = 30


class AuthError(HTTPException):
    """401/403 kèm mã lỗi. Không cài handler thì FastAPI vẫn trả đúng status."""

    def __init__(self, status_code: int, code: str, detail: str):
        headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.code = code


def principal_from_claims(claims: dict[str, Any]) -> Principal:
    """`azp` = client được cấp token: `agent-*` là agent làm thay `sub` (design doc 4.3)."""
    sub = claims["sub"]
    azp = claims.get("azp") or ""
    if azp.startswith(AGENT_CLIENT_PREFIX):
        actor = Actor(type="agent", id=azp, on_behalf_of=sub)
    elif azp.startswith(SERVICE_CLIENT_PREFIX):
        actor = Actor(type="service", id=azp)
    else:
        actor = Actor(type="user", id=sub)
    return Principal(
        user_id=sub,
        roles=list(claims.get("realm_access", {}).get("roles", [])),
        seller_id=claims.get("seller_id"),
        actor=actor,
        scopes=(claims.get("scope") or "").split(),
        email=claims.get("email"),
        name=claims.get("name"),
        username=claims.get("preferred_username"),
    )


class JWTVerifier:
    """Kiểm chữ ký qua JWKS (cache; `kid` lạ thì tải lại), `iss`, `aud`, `exp`."""

    def __init__(
        self,
        issuer: str,
        audience: str,
        jwks_url: str | None = None,
        algorithms: list[str] | None = None,
        leeway_seconds: int = 30,
        jwk_client: Any = None,
    ):
        self.issuer = issuer
        self.audience = audience
        self.algorithms = algorithms or ["RS256"]
        self.leeway = leeway_seconds
        self.jwk_client = jwk_client or jwt.PyJWKClient(
            jwks_url or f"{issuer.rstrip('/')}/protocol/openid-connect/certs",
            cache_keys=True,
            lifespan=300,
            timeout=5,
        )

    def verify(self, token: str) -> Principal:
        try:
            key = self.jwk_client.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=self.algorithms,
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWKClientConnectionError as e:
            # Không lấy được JWKS là lỗi phía mình, không phải token sai (RB-08)
            raise HTTPException(status_code=503, detail="Không lấy được JWKS từ IdP") from e
        except jwt.PyJWTError as e:
            raise AuthError(401, "INVALID_TOKEN", f"Token không hợp lệ: {type(e).__name__}") from e
        return principal_from_claims(claims)


@lru_cache(maxsize=1)
def get_verifier() -> JWTVerifier:
    """Dependency tạo verifier một lần từ env. Test thay bằng `app.dependency_overrides`."""
    s = AuthSettings()
    if not s.oidc_audience:
        raise RuntimeError("OIDC_AUDIENCE chưa set — mỗi service phải khai client id của mình")
    return JWTVerifier(
        issuer=s.oidc_issuer,
        audience=s.oidc_audience,
        jwks_url=s.oidc_jwks_url,
        algorithms=s.oidc_algorithms,
        leeway_seconds=s.oidc_leeway_seconds,
    )


_bearer = HTTPBearer(auto_error=False)


def current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    verifier: JWTVerifier = Depends(get_verifier),
) -> Principal:
    """FastAPI dependency: thiếu token → 401; token sai chữ ký/`aud`/hết hạn → 401."""
    if credentials is None:
        raise AuthError(401, "UNAUTHENTICATED", "Thiếu header Authorization: Bearer <token>")
    return verifier.verify(credentials.credentials)


def require_role(*roles: str):
    """Có ít nhất một trong các vai trò realm, ngược lại 403."""

    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if not set(roles) & set(principal.roles):
            raise AuthError(403, "ROLE_REQUIRED", f"Cần một trong các vai trò: {', '.join(roles)}")
        return principal

    return dependency


def require_scope(*scopes: str):
    """Token của agent phải có **đủ** các scope; thiếu → 403.

    Chỉ áp cho agent: scope là giới hạn của token đã đổi (token exchange). User tự làm
    được giới hạn bằng vai trò (`require_role`), token của app không mang scope nghiệp vụ.
    """

    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.is_agent:
            missing = [s for s in scopes if s not in principal.scopes]
            if missing:
                raise AuthError(403, "SCOPE_REQUIRED", f"Token agent thiếu scope: {', '.join(missing)}")
        return principal

    return dependency


def require_seller(agent_scope: str | None = None):
    """Người bán có gian hàng: `seller_id` lấy từ token, không bao giờ từ request.

    Token agent làm thay người bán chỉ qua được khi endpoint nêu `agent_scope` và token có đúng scope đó.
    """

    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if "seller" not in principal.roles or not principal.seller_id or principal.actor.type == "service":
            raise AuthError(403, "SELLER_REQUIRED", "Cần tài khoản người bán có gian hàng")
        if principal.is_agent:
            if agent_scope is None:
                raise AuthError(403, "USER_TOKEN_REQUIRED", "Việc này người bán phải tự làm")
            if agent_scope not in principal.scopes:
                raise AuthError(403, "SCOPE_REQUIRED", f"Token agent thiếu scope: {agent_scope}")
        return principal

    return dependency


def require_user_actor(principal: Principal = Depends(current_principal)) -> Principal:
    """Chỉ user tự gọi (không phải token agent/service) — endpoint đọc/sửa dữ liệu cá nhân,
    duyệt hành động của agent (threat A3)."""
    if principal.actor.type != "user":
        raise AuthError(403, "USER_TOKEN_REQUIRED", "Endpoint này chỉ nhận token của chính người dùng")
    return principal


def _trace_id() -> str | None:
    try:
        from opentelemetry import trace
    except ImportError:
        return None
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


async def _auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
    title = "Unauthorized" if exc.status_code == 401 else "Forbidden"
    body = {
        "type": f"https://errors.ecom.local/{exc.code.lower().replace('_', '-')}",
        "title": title,
        "status": exc.status_code,
        "code": exc.code,
        "detail": exc.detail,
        "trace_id": _trace_id(),
    }
    return JSONResponse(
        body, status_code=exc.status_code, headers=exc.headers, media_type="application/problem+json"
    )


def install_auth_error_handler(app: FastAPI) -> None:
    """Lỗi 401/403 theo định dạng API_GUIDELINES mục 4."""
    app.add_exception_handler(AuthError, _auth_error_handler)


def require_service(*client_ids: str):
    """Chỉ service account có tên trong danh sách (`svc-…`) — endpoint nội bộ chạm tiền/hàng."""

    def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.actor.type != "service" or principal.actor.id not in client_ids:
            raise AuthError(403, "SERVICE_TOKEN_REQUIRED", "Endpoint nội bộ, chỉ service được cấp quyền gọi")
        return principal

    return dependency
