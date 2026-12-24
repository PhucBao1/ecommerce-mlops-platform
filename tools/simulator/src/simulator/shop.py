"""Gọi API thật của sàn, giống những gì BFF của storefront gọi. ID nào cũng có tiền tố `sim-` nên event mang
`simulated=true` (ecom_events.envelope)."""

import threading
import time
import uuid
from datetime import datetime, timezone

import httpx
from pydantic_settings import BaseSettings

ADDRESS = {"full_name": "Khách mô phỏng", "phone": "0900000000", "line": "1 Đường Thử Nghiệm", "province": "Hà Nội"}


class Settings(BaseSettings):
    oidc_issuer: str = "http://auth.localhost/realms/ecom"
    simulator_client_secret: str = ""
    simulator_user_password: str = ""
    simulated_users: int = 100
    catalog_url: str = "http://catalog:8000"
    search_url: str = "http://search:8000"
    cart_url: str = "http://cart-order:8000"
    tracking_url: str = "http://tracking-ingest:8000"
    recommendation_url: str = "http://recommendation:8000"
    payment_url: str = "http://payment-sim:8000"


class Shop:
    """Dùng chung cho mọi phiên; httpx.Client an toàn giữa các luồng."""

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.http = httpx.Client(timeout=15, transport=transport, limits=httpx.Limits(max_connections=64))
        self._tokens: dict[str, tuple[str, float]] = {}
        self._products: dict[str, dict | None] = {}
        self._lock = threading.Lock()

    def token(self, user: str) -> str:
        with self._lock:
            token, expires = self._tokens.get(user, ("", 0.0))
            if time.monotonic() >= expires:
                r = self.http.post(f"{self.settings.oidc_issuer}/protocol/openid-connect/token", data={
                    "grant_type": "password", "client_id": "simulator", "client_secret": self.settings.simulator_client_secret,
                    "username": user, "password": self.settings.simulator_user_password})
                r.raise_for_status()
                token = r.json()["access_token"]
                self._tokens[user] = token, time.monotonic() + r.json()["expires_in"] - 30
            return token

    def products(self, ids: list[str]) -> dict[str, dict]:
        missing = [i for i in dict.fromkeys(ids) if i not in self._products]
        for start in range(0, len(missing), 50):
            part = missing[start:start + 50]
            r = self.http.get(f"{self.settings.catalog_url}/v1/products", params={"ids": ",".join(part)})
            r.raise_for_status()
            found = {p["id"]: p for p in r.json()["items"]}
            self._products.update({i: found.get(i) for i in part})
        return {i: p for i in ids if (p := self._products[i])}


class Visit:
    """Một phiên của một khách. `user`: tên tài khoản mô phỏng, chỉ có khi phiên đi tới giỏ hàng."""

    def __init__(self, shop: Shop, visitor: str, user: str | None = None):
        self.shop, self.user = shop, user
        self.headers = {"X-Visitor-Id": f"sim-{visitor}"[:64], "X-Session-Id": f"sim-{uuid.uuid4()}"}
        self._events: list[dict] = []

    def _auth(self) -> dict:
        return {**self.headers, **({"Authorization": f"Bearer {self.shop.token(self.user)}"} if self.user else {})}

    def track(self, event: str, **properties) -> None:
        self._events.append({"event": f"track.{event}.v1", "occurred_at": datetime.now(timezone.utc).isoformat(),
                             "properties": properties})
        if len(self._events) >= 20:
            self.flush()

    def flush(self) -> None:
        if not self._events:
            return
        body = {"session_id": self.headers["X-Session-Id"], "events": self._events}
        self._events = []
        r = self.shop.http.post(f"{self.shop.settings.tracking_url}/v1/track", json=body, headers=self._auth())
        r.raise_for_status()
        if r.json()["rejected"]:
            raise RuntimeError(f"tracking từ chối event: {r.json()['rejected']}")

    def search(self, query: str) -> dict:
        r = self.shop.http.get(f"{self.shop.settings.search_url}/v1/search", params={"q": query}, headers=self.headers)
        r.raise_for_status()
        body = r.json()
        self.track("search.submitted", search_request_id=body["search_request_id"], ranker_version=body["ranker_version"],
                   result_count=body["total"], filters=[])
        return body

    def home(self) -> dict:
        self.track("page.viewed", page="/", referrer=None)
        r = self.shop.http.post(f"{self.shop.settings.recommendation_url}/v1/recommendations", headers=self._auth(),
                                json={"slot": "home.for_you", "top_k": 12})
        r.raise_for_status()
        body = r.json()
        if body["items"]:
            self.track("recommendation.impressed", recommendation_id=body["recommendation_id"], slot=body["slot"],
                       model_version=body["model_version"], product_ids=[i["product_id"] for i in body["items"]])
        return body

    def _cart(self, method: str, path: str = "", **kwargs) -> httpx.Response:
        return self.shop.http.request(method, f"{self.shop.settings.cart_url}/v1/carts/me{path}", headers=self._auth(), **kwargs)

    def add_to_cart(self, variant_id: str, source: str) -> bool:
        r = self._cart("POST", "/items", json={"variant_id": variant_id, "quantity": 1})
        if r.status_code in (404, 409, 422):  # hết hàng, ngừng bán, giỏ đầy: khách thật cũng gặp
            return False
        r.raise_for_status()
        self.track("cart_item.added", variant_id=variant_id, quantity=1, source=source)
        return True

    def checkout(self, *, online: bool, pay: bool = True) -> str:
        """Trạng thái đơn hoặc mã lỗi. `online`: qua cổng thanh toán giả lập, ngược lại COD."""
        cart = self._cart("GET").json()
        for line in cart["items"]:
            if line["available"] < line["quantity"]:
                cart = self._cart("DELETE", f"/items/{line['variant_id']}").json()
        if not cart["items"]:
            return "EMPTY_CART"
        self.track("checkout.started", cart_value_cents=cart["total_cents"], item_count=cart["item_count"])
        self.flush()  # event giao diện phải có trước đơn để nối đơn với trình duyệt
        r = self.shop.http.post(f"{self.shop.settings.cart_url}/v1/checkout", json={
            "address": ADDRESS, "payment_method": "simulated" if online else "cod", "expected_total_cents": cart["total_cents"],
        }, headers={**self._auth(), "Idempotency-Key": str(uuid.uuid4())})
        if r.status_code in (400, 409, 422, 429):
            return r.json().get("code", "ERROR")
        r.raise_for_status()
        order = r.json()
        if order["payment_redirect_url"]:
            path = httpx.URL(order["payment_redirect_url"]).path
            self.shop.http.post(f"{self.shop.settings.payment_url}{path}", data={"result": "success" if pay else "cancel"})
        return order["status"]
