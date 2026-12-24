"""Chặn agent làm quá mức khách cho phép (identity-and-auth 4.3).

    @router.post("/items", dependencies=[Depends(require_scope("cart:write")), Depends(require_delegation(2))])

Khách tự làm thì không kiểm. Env của service gọi: `IDENTITY_URL`, `SVC_CLIENT_ID`, `SVC_CLIENT_SECRET`.
"""

import logging
import threading
import time
from functools import lru_cache

import httpx
from fastapi import Depends
from pydantic_settings import BaseSettings, SettingsConfigDict

from ecom_common.auth import AuthError, Principal, current_principal
from ecom_common.problems import ProblemError
from ecom_common.service_client import ServiceClient, ServiceToken

logger = logging.getLogger(__name__)
CACHE_SECONDS = 5  # thu hồi phải có hiệu lực dưới 30 giây (US-2.6 AC1)
CACHE_SIZE = 10_000


class DelegationSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    identity_url: str = "http://identity:8000"
    svc_client_id: str = ""
    svc_client_secret: str = ""


class Delegations:
    def __init__(self, http: ServiceClient, *, ttl: float = CACHE_SECONDS):
        self._http = http
        self._ttl = ttl
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, str], tuple[float, int]] = {}

    def mode(self, user_id: str, agent: str, *, fresh: bool = False) -> int:
        key = (user_id, agent)
        cached = self._cache.get(key)
        if cached and not fresh and cached[0] > time.monotonic():
            return cached[1]
        asked = time.monotonic()  # tính hạn từ lúc hỏi, không phải lúc có trả lời
        try:
            response = self._http.request("GET", "/v1/delegations/active", params={"user": user_id, "agent": agent})
            response.raise_for_status()
            mode = int(response.json()["mode"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            # Không biết khách cho phép tới đâu thì không cho làm
            logger.warning("delegation_lookup_failed", extra={"error": type(exc).__name__})
            raise ProblemError(503, "DELEGATION_UNAVAILABLE", "Chưa kiểm được quyền của trợ lý, thử lại sau",
                               headers={"Retry-After": "5"}) from exc
        with self._lock:
            if len(self._cache) >= CACHE_SIZE:
                self._cache.clear()
            self._cache[key] = (asked + self._ttl, mode)
        return mode


@lru_cache(maxsize=1)
def get_delegations() -> Delegations:
    s = DelegationSettings()
    return Delegations(ServiceClient(s.identity_url, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=3))


def require_delegation(min_mode: int, *, fresh: bool = False):
    """`fresh`: bỏ cache, dùng cho hành động tốn tiền."""

    def dependency(principal: Principal = Depends(current_principal),
                   delegations: Delegations = Depends(get_delegations)) -> Principal:
        if principal.is_agent and delegations.mode(principal.user_id, principal.actor.id, fresh=fresh) < min_mode:
            raise AuthError(403, "DELEGATION_MODE", f"Khách chưa cho trợ lý làm việc này (cần chế độ {min_mode})")
        return principal

    return dependency
