"""Gọi service nội bộ bằng service account (client credentials của Keycloak).

    payments = ServiceClient("http://payment-sim:8000", ServiceToken("svc-cart-order", secret))
    payments.request("POST", "/v1/payments", json=..., idempotency_key=order_id)
"""

import logging
import threading
import time

import httpx

from ecom_common.auth import AuthSettings

logger = logging.getLogger(__name__)
RETRY_STATUS = {502, 503, 504}


class ServiceToken:
    """Giữ access token tới trước khi hết hạn 30 giây; an toàn khi nhiều luồng cùng hỏi."""

    def __init__(self, client_id: str, client_secret: str, *, token_url: str | None = None,
                 transport: httpx.BaseTransport | None = None):
        self._data = {"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret}
        self._url = token_url or f"{AuthSettings().oidc_issuer.rstrip('/')}/protocol/openid-connect/token"
        self._http = httpx.Client(timeout=5, transport=transport)
        self._lock = threading.Lock()
        self._token: str | None = None
        self._expires = 0.0

    def get(self) -> str:
        with self._lock:
            if self._token is None or time.monotonic() >= self._expires:
                response = self._http.post(self._url, data=self._data)
                response.raise_for_status()
                body = response.json()
                self._token = body["access_token"]
                self._expires = time.monotonic() + max(body.get("expires_in", 60) - 30, 5)
            return self._token


class ServiceClient:
    """httpx có token, truyền `traceparent`, và thử lại khi lỗi mạng/5xx tạm thời.

    Chỉ thử lại khi gọi lại an toàn: GET, hoặc POST có `idempotency_key`.
    """

    def __init__(self, base_url: str, token: ServiceToken | None = None, *, timeout: float = 5,
                 retries: int = 2, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)
        self._token = token
        self._retries = retries

    def request(self, method: str, path: str, *, idempotency_key: str | None = None, **kwargs) -> httpx.Response:
        headers = dict(kwargs.pop("headers", None) or {})
        if self._token:
            headers["Authorization"] = f"Bearer {self._token.get()}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        _inject_trace(headers)
        attempts = 1 + (self._retries if method == "GET" or idempotency_key else 0)
        for attempt in range(1, attempts + 1):
            try:
                response = self._http.request(method, path, headers=headers, **kwargs)
                if response.status_code not in RETRY_STATUS or attempt == attempts:
                    return response
            except httpx.TransportError:
                if attempt == attempts:
                    raise
            time.sleep(0.2 * 2 ** (attempt - 1))
        raise AssertionError("không tới được đây")


def _inject_trace(headers: dict) -> None:
    try:
        from opentelemetry.propagate import inject
    except ImportError:
        return
    inject(headers)
