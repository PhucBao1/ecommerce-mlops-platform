"""Email người nhận cho notification (design doc notification 4.2).

Email nằm ở Keycloak; đọc bằng service account chỉ có quyền `view-users`, không lưu bản sao, không log.
"""

from functools import lru_cache

import httpx
from ecom_common.auth import AuthSettings, require_service
from ecom_common.problems import ProblemError, not_found
from ecom_common.service_client import ServiceClient, ServiceToken
from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel

from identity.settings import get_settings

router = APIRouter(prefix="/v1/internal", tags=["internal"])


class Contact(BaseModel):
    email: str


@lru_cache(maxsize=1)
def get_keycloak() -> ServiceClient:
    s = get_settings()
    admin = AuthSettings().oidc_issuer.rstrip("/").replace("/realms/", "/admin/realms/")
    return ServiceClient(admin, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=5)


@router.get("/users/{user_id}/contact", response_model=Contact, dependencies=[Depends(require_service("svc-notification"))])
def get_contact(user_id: str = Path(pattern=r"^[A-Za-z0-9-]{1,64}$"), keycloak: ServiceClient = Depends(get_keycloak)):
    """404 khi tài khoản không còn, đã khóa hoặc chưa xác minh email: không gửi thư tới địa chỉ chưa xác minh."""
    try:
        response = keycloak.request("GET", f"/users/{user_id}")
        if response.status_code != 404:
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ProblemError(503, "IDP_UNAVAILABLE", "Chưa đọc được tài khoản, thử lại sau", headers={"Retry-After": "5"}) from exc
    user = response.json() if response.status_code == 200 else {}
    if not (user.get("enabled") and user.get("emailVerified") and user.get("email")):
        raise not_found("email")
    return Contact(email=user["email"])
