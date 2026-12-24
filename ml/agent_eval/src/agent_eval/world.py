"""Nói chuyện với stack eval: tạo khách mới cho mỗi lần chạy, dựng trạng thái đầu, đọc trạng thái cuối.

Trạng thái giỏ, đơn, mandate gắn với từng khách và catalog chỉ đọc, nên mỗi lần chạy một khách mới là đủ cách ly và
nhiều tác vụ chạy song song được.
"""

import json
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from functools import lru_cache

import httpx

KEYCLOAK = "http://127.0.0.1:19080"
IDENTITY = "http://127.0.0.1:19001"
ORDERS = "http://127.0.0.1:19002"
AGENT = "http://127.0.0.1:19003"
CATALOG = "http://127.0.0.1:19005"
SEARCH_PROXY = "http://127.0.0.1:19006"
TOKEN_SECONDS = 200  # token sống 300 giây
ADDRESS = {"label": "Nhà", "full_name": "Khách Kiểm Thử", "phone": "0900000000", "line": "1 đường Kiểm Thử",
           "province": "Hà Nội", "is_default": True}


class InfraError(Exception):
    """Lỗi của stack hay nhà cung cấp LLM: lần chạy bị bỏ, không tính cho agent."""


_ops_lock = threading.Lock()
_http = httpx.Client(timeout=120, limits=httpx.Limits(max_connections=50))


def _send(method: str, url: str, *, ok=(200, 201, 204), **kwargs) -> httpx.Response:
    try:
        r = _http.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise InfraError(f"{method} {url}: {type(exc).__name__}") from exc
    if r.status_code not in ok:
        raise InfraError(f"{method} {url}: HTTP {r.status_code} {r.text[:200]}")
    return r


def _password_token(realm: str, client_id: str, username: str, password: str) -> str:
    return _send("POST", f"{KEYCLOAK}/realms/{realm}/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": client_id, "username": username, "password": password}).json()["access_token"]


@dataclass
class Turn:
    """Những gì khách thấy sau một lần nhắn hoặc bấm nút."""

    text: str = ""
    cards: list[dict] = field(default_factory=list)  # trạng thái mới nhất của từng hành động
    tools: list[dict] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def pending(self) -> list[dict]:
        return [c for c in self.cards if c["status"] == "PENDING"]


class Customer:
    def __init__(self, username: str, password: str):
        self._login = (username, password)
        self._token, self._until = "", 0.0
        self._lock = threading.Lock()  # Keycloak từ chối hai lần đăng nhập cùng lúc của một tài khoản (chống dò mật khẩu)
        self.username = username

    def _headers(self, **extra) -> dict:
        with self._lock:
            if time.monotonic() > self._until:
                self._token, self._until = _password_token("ecom", "dev-cli", *self._login), time.monotonic() + TOKEN_SECONDS
        return {"Authorization": f"Bearer {self._token}", **extra}

    def call(self, method: str, url: str, body=None, **kwargs):
        r = _send(method, url, json=body, headers=self._headers(**{"Idempotency-Key": str(uuid.uuid4())}), **kwargs)
        return r.json() if r.content else None

    @classmethod
    def create(cls) -> "Customer":
        username, password = f"eval-{uuid.uuid4().hex[:12]}", uuid.uuid4().hex
        admin = _password_token("master", "admin-cli", os.getenv("KEYCLOAK_ADMIN_USER") or "admin", os.environ["KEYCLOAK_ADMIN_PASSWORD"])
        _send("POST", f"{KEYCLOAK}/admin/realms/ecom/users", headers={"Authorization": f"Bearer {admin}"}, json={
            "username": username, "enabled": True, "emailVerified": True, "firstName": "Khách", "lastName": "Eval",
            "email": f"{username}@example.test", "credentials": [{"type": "password", "value": password, "temporary": False}]})
        return cls(username, password)

    # --- trạng thái đầu
    def set_mode(self, mode: int, limit: dict | None = None) -> None:
        body = {"mode": mode}
        if mode == 4:
            limit = {"max_orders": 1, **(limit or {"max_order_cents": 5000})}
            total = limit["max_order_cents"] * limit["max_orders"]
            body |= {"max_order_cents": limit["max_order_cents"], "max_total_cents": total}
        self.call("POST", f"{IDENTITY}/v1/users/me/delegations", body)
        if mode == 4:
            address = self.call("POST", f"{IDENTITY}/v1/users/me/addresses", ADDRESS)
            category = limit.get("category")
            mandate = self.call("POST", f"{IDENTITY}/v1/mandates/open", {"constraints": {
                "max_orders": limit["max_orders"], "max_order_cents": limit["max_order_cents"], "max_total_cents": total,
                "category_ids": [category_id(category)] if category else None, "product_ids": None, "ship_to_address_id": address["id"]}})
            self.call("POST", f"{IDENTITY}/v1/mandates/{mandate['id']}:approve")

    def fill_cart(self, items: dict[str, int]) -> None:
        for pid, quantity in items.items():
            self.call("POST", f"{ORDERS}/v1/carts/me/items", {"variant_id": f"var_{pid}", "quantity": quantity})

    def place_order(self, items: dict[str, int], status: str = "CONFIRMED") -> str:
        self.fill_cart(items)
        total = self.call("GET", f"{ORDERS}/v1/carts/me")["total_cents"]
        address = {k: ADDRESS[k] for k in ("full_name", "phone", "line", "province")}
        order = self.call("POST", f"{ORDERS}/v1/checkout", {"address": address, "payment_method": "cod", "expected_total_cents": total})["order_id"]
        steps = {"CONFIRMED": [], "SHIPPED": ["ship"], "DELIVERED": ["ship", "deliver"]}[status]
        for step in steps:
            ops().call("POST", f"{ORDERS}/v1/orders/{order}:{step}")
        return order

    # --- trạng thái cuối
    def snapshot(self) -> dict:
        cart = self.call("GET", f"{ORDERS}/v1/carts/me")
        orders = self.call("GET", f"{ORDERS}/v1/orders?page_size=50")["items"]
        mandates = self.call("GET", f"{IDENTITY}/v1/users/me/mandates")["items"]
        return {
            "cart": {i["variant_id"].removeprefix("var_"): i["quantity"] for i in cart["items"]},
            "orders": {o["id"]: {"status": o["status"], "total_cents": o["total_cents"],
                                 "items": {i["variant_id"].removeprefix("var_"): i["quantity"] for i in o["items"]}} for o in orders},
            "limit": next(({k: m[k] for k in ("used_orders", "used_cents")} | {"constraints": m["constraints"]}
                           for m in mandates if m["kind"] == "open"), None),
        }

    # --- hội thoại
    def open_chat(self) -> str:
        return self.call("POST", f"{AGENT}/v1/conversations", {})["id"]

    def say(self, chat: str, text: str) -> Turn:
        return self._stream(f"{AGENT}/v1/conversations/{chat}/messages", {"text": text})

    def decide(self, card: dict, approve: bool) -> Turn:
        if card["tool"] == "propose_cart":  # giao diện thật cũng duyệt mandate ở identity trước
            self.call("POST", f"{IDENTITY}/v1/mandates/{card['mandate_id']}:{'approve' if approve else 'reject'}")
        return self._stream(f"{AGENT}/v1/agent-actions/{card['id']}:{'approve' if approve else 'reject'}", None)

    def actions(self, chat: str) -> list[dict]:
        """Mọi hành động ghi của hội thoại, theo trạng thái server lưu."""
        detail = self.call("GET", f"{AGENT}/v1/conversations/{chat}")
        return [p["data"] for m in detail["messages"] for p in m["parts"] if p["type"] == "data-action"]

    def _stream(self, url: str, body) -> Turn:
        out, cards, start = Turn(), {}, time.monotonic()
        try:
            with _http.stream("POST", url, json=body, headers=self._headers()) as r:
                if r.status_code != 200:
                    raise InfraError(f"POST {url}: HTTP {r.status_code} {r.read()[:200]!r}")
                for line in r.iter_lines():
                    if not line.startswith("data: {"):
                        continue
                    chunk = json.loads(line[6:])
                    kind = chunk["type"]
                    if kind == "text-delta":
                        out.text += chunk["delta"]
                    elif kind == "tool-input-available":
                        out.tools.append({"name": chunk["toolName"], "input": chunk["input"]})
                    elif kind == "data-action":
                        cards[chunk["data"]["id"]] = chunk["data"]
                    elif kind == "error":
                        raise InfraError(f"agent: {chunk.get('errorText')}")
        except httpx.HTTPError as exc:
            raise InfraError(f"POST {url}: {type(exc).__name__}") from exc
        out.cards, out.seconds = list(cards.values()), time.monotonic() - start
        return out


@lru_cache(maxsize=1)
def _ops() -> Customer:
    return Customer("ops1", os.environ["KC_DEV_USER_PASSWORD"])


def ops() -> Customer:
    with _ops_lock:
        return _ops()


def category_id(name: str) -> str:
    items = _send("GET", f"{CATALOG}/v1/categories", params={"max_level": 2}).json()["items"]
    return next(c["id"] for c in items if c["name"] == name)


def reverse_search(reverse: bool) -> None:
    _send("POST", f"{SEARCH_PROXY}/order", json={"reversed": reverse})
