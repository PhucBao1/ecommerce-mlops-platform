"""Gọi API nghiệp vụ thay khách, mỗi lần bằng một token hẹp đổi từ token của khách (identity-and-auth 4.3)."""

import logging
import threading
from functools import lru_cache

import httpx
from ecom_common.auth import AuthSettings
from ecom_common.service_client import ServiceClient

from agent_api.settings import get_settings

logger = logging.getLogger(__name__)
CLIENT_ID = "agent-buyer"


class ToolError(Exception):
    """Lỗi kể lại được cho model và khách; không chứa chi tiết nội bộ."""

    def __init__(self, message: str, code: str = "UNAVAILABLE", *, uncertain: bool = False):
        super().__init__(message)
        self.code = code
        self.uncertain = uncertain  # không rõ phía kia đã làm hay chưa


class Backends:
    """Kết nối dùng chung giữa các lượt; không giữ gì của khách."""

    def __init__(self, *, transport: httpx.BaseTransport | None = None):
        s = get_settings()
        self._services = {name: ServiceClient(url, timeout=5, retries=1, transport=transport) for name, url in {
            "search": s.search_url, "catalog": s.catalog_url, "review": s.review_url,
            "recommendation": s.recommendation_url, "cart-order": s.cart_order_url, "identity": s.identity_url,
        }.items()}
        self._idp = httpx.Client(timeout=5, transport=transport)
        self._token_url = f"{AuthSettings().oidc_issuer.rstrip('/')}/protocol/openid-connect/token"

    def exchange(self, user_token: str, audience: str, scope: str) -> str:
        response = self._idp.post(self._token_url, auth=(CLIENT_ID, get_settings().kc_client_secret_agent_buyer), data={
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "subject_token": user_token,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token", "audience": audience, "scope": scope})
        response.raise_for_status()
        return response.json()["access_token"]

    def request(self, service: str, method: str, path: str, **kwargs) -> httpx.Response:
        return self._services[service].request(method, path, **kwargs)


@lru_cache(maxsize=1)
def get_backends() -> Backends:
    return Backends()


class CustomerApi:
    """Quyền của một khách trong một lượt. Token chỉ nằm trong bộ nhớ, không vào checkpoint hay log."""

    def __init__(self, user_token: str, backends: Backends):
        self._user_token = user_token
        self._backends = backends
        self._tokens: dict[tuple[str, str], str] = {}
        self._lock = threading.Lock()

    def _token(self, audience: str, scope: str) -> str:
        with self._lock:
            key = (audience, scope)
            if key not in self._tokens:
                self._tokens[key] = self._backends.exchange(self._user_token, audience, scope)
            return self._tokens[key]

    def call(self, service: str, method: str, path: str, *, scope: str | None = None, **kwargs) -> dict:
        """`scope=None`: API công khai, không gửi token."""
        try:
            headers = {"Authorization": f"Bearer {self._token(service, scope)}"} if scope else {}
            response = self._backends.request(service, method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            logger.warning("backend_unreachable", extra={"service": service, "error": type(exc).__name__})
            raise ToolError("Hệ thống đang bận, chưa lấy được thông tin này", uncertain=True) from exc
        if response.is_success:
            return response.json() if response.content else {}
        try:
            problem = response.json()
        except ValueError:
            problem = {}
        code = problem.get("code", f"HTTP_{response.status_code}")
        logger.info("backend_refused", extra={"service": service, "status": response.status_code, "code": code})
        if response.status_code >= 500:
            raise ToolError("Hệ thống đang bận, chưa lấy được thông tin này", code, uncertain=True)
        raise ToolError(problem.get("detail") or "Yêu cầu không hợp lệ", code)

    def mode(self) -> int:
        """Chế độ khách đang cho phép. Không hỏi được thì coi như chỉ tư vấn."""
        try:
            items = self.call("identity", "GET", "/v1/users/me/delegations", scope="delegation:read")["items"]
        except (ToolError, KeyError):
            return 1
        return max((d["mode"] for d in items), default=1)

    def _mandates(self) -> list[dict]:
        return self.call("identity", "GET", "/v1/users/me/mandates", scope="delegation:read")["items"]

    def mandate_status(self, mandate_id: str) -> str | None:
        return next((m["status"] for m in self._mandates() if m["id"] == mandate_id), None)

    def purchase_mandate(self) -> dict | None:
        """Hạn mức đặt đơn đang có hiệu lực; identity giữ cho nó là duy nhất."""
        return next((m for m in self._mandates() if m["kind"] == "open" and m["status"] == "APPROVED"), None)

    def remembers(self) -> bool:
        try:
            return bool(self.call("identity", "GET", "/v1/users/me/consents", scope="delegation:read").get("agent_memory"))
        except ToolError:
            return False
