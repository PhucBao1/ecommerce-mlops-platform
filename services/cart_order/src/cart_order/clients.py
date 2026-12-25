"""Gọi catalog (giá, tên) và payment-sim. Test thay `get_catalog` / `get_payments`."""

import uuid
from functools import lru_cache

import httpx
from ecom_common.delegation import DelegationSettings
from ecom_common.problems import ProblemError
from ecom_common.service_client import ServiceClient, ServiceToken

from cart_order.settings import get_settings


class PaymentUnavailable(Exception):
    """payment-sim không trả lời được; thử lại sau."""


class Catalog:
    def __init__(self, http: ServiceClient, internal: ServiceClient):
        self._http = http  # API công khai, không token: checkout không phụ thuộc Keycloak
        self._internal = internal

    def variants(self, ids: list[str]) -> dict[str, dict]:
        """Thông tin hiện tại; biến thể không còn bán thì không có trong kết quả."""
        if not ids:
            return {}
        try:
            response = self._http.request("GET", "/v1/variants", params={"ids": ",".join(ids)})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProblemError(503, "CATALOG_UNAVAILABLE", "Chưa lấy được giá sản phẩm, thử lại sau",
                               headers={"Retry-After": "5"}) from exc
        return {v["variant_id"]: v for v in response.json()["items"]}

    def owners(self, ids: list[str]) -> dict[str, dict]:
        """Shop của biến thể, kể cả hàng nháp và đã ẩn."""
        try:
            response = self._internal.request("GET", "/v1/internal/variants", params={"ids": ",".join(ids)})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProblemError(503, "CATALOG_UNAVAILABLE", "Chưa kiểm được sản phẩm, thử lại sau",
                               headers={"Retry-After": "5"}) from exc
        return {v["variant_id"]: v for v in response.json()["items"]}


class Payments:
    def __init__(self, http: ServiceClient):
        self._http = http

    def _call(self, method: str, path: str, *, ok: tuple[int, ...], **kwargs) -> httpx.Response:
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise PaymentUnavailable(type(exc).__name__) from exc
        if response.status_code not in ok:
            raise PaymentUnavailable(f"HTTP {response.status_code}")
        return response

    @staticmethod
    def _key(purpose: str, order_id: str) -> str:
        # Suy ra từ mã đơn: gọi lại từ request khác hay từ job nền vẫn là cùng một khóa
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ecom:{purpose}:{order_id}"))

    def create(self, *, order_id: str, user_id: str, provider: str, amount_cents: int) -> dict:
        return self._call("POST", "/v1/payments", ok=(200, 201), idempotency_key=self._key("pay", order_id), json={
            "order_id": order_id, "user_id": user_id, "provider": provider, "amount_cents": amount_cents,
            "return_url": f"{get_settings().storefront_url}/orders/{order_id}",
        }).json()

    def cancel(self, order_id: str) -> dict | None:
        """Trạng thái cuối sau khi đóng giao dịch; None nếu đơn chưa từng có thanh toán."""
        response = self._call("POST", f"/v1/payments/by-order/{order_id}:cancel", ok=(200, 404))
        return response.json() if response.status_code == 200 else None

    def refund(self, payment_id: str, order_id: str) -> None:
        self._call("POST", f"/v1/payments/{payment_id}:refund", ok=(200,),
                   idempotency_key=self._key("refund", order_id))

    def refund_part(self, payment_id: str, return_id: str, seller_id: str, amount_cents: int) -> None:
        """Hoàn tiền một yêu cầu trả; payment-sim cũng chặn trùng theo `return_id`."""
        self._call("POST", f"/v1/payments/{payment_id}:refund", ok=(200,), idempotency_key=self._key("refund-return", return_id),
                   json={"amount_cents": amount_cents, "return_id": return_id, "seller_id": seller_id})

    def by_orders(self, order_ids: list[str]) -> dict[str, dict]:
        response = self._call("GET", "/v1/payments", ok=(200,), params={"order_ids": ",".join(order_ids)})
        return {p["order_id"]: p for p in response.json()["items"]}


CART_KEYS = ("variant_id", "product_id", "title", "unit_price_cents", "quantity")


class MandateUnavailable(Exception):
    """Không rõ identity đã nhận hay chưa; hỏi lại bằng cùng mã đơn là an toàn."""


class Mandates:
    def __init__(self, http: ServiceClient):
        self._http = http

    def authorize(self, mandate_id: str, *, order_id: str, user_id: str, agent: str, items: list[dict]) -> dict:
        """Xin đặt đơn trong hạn mức. Trả mandate đóng và địa chỉ giao; bị từ chối thì ném lỗi kèm lý do."""
        body = {"order_id": order_id, "user_id": user_id, "agent": agent, "payment_method": "cod",
                "items": [{k: i[k] for k in (*CART_KEYS, "category_ids")} for i in items]}
        try:
            # Idempotency-Key chỉ để client được phép thử lại; identity chống trùng theo order_id
            response = self._http.request("POST", f"/v1/mandates/{mandate_id}:authorize", idempotency_key=order_id, json=body)
        except httpx.HTTPError as exc:
            raise MandateUnavailable(type(exc).__name__) from exc
        if response.is_success:
            return response.json()
        problem = response.json() if response.status_code in (403, 404, 409) else {}
        if problem.get("code") in (None, "SERVICE_TOKEN_REQUIRED"):
            raise MandateUnavailable(f"HTTP {response.status_code}")
        raise ProblemError(response.status_code, problem["code"], problem["detail"], errors=problem.get("errors"))

    def release(self, order_id: str, user_id: str) -> None:
        try:
            response = self._http.request("POST", f"/v1/mandates/by-order/{order_id}:release", idempotency_key=order_id,
                                          json={"user_id": user_id, "reason": "ORDER_NOT_PLACED"})
        except httpx.HTTPError as exc:
            raise MandateUnavailable(type(exc).__name__) from exc
        if not response.is_success:
            raise MandateUnavailable(f"HTTP {response.status_code}")

    def verify_cart(self, mandate_id: str, user_id: str, items: list[dict]) -> None:
        """Giỏ sắp đặt đúng là giỏ khách đã duyệt; không thì ném lỗi của identity (US-2.4 AC2)."""
        try:
            response = self._http.request("POST", f"/v1/mandates/{mandate_id}:verify-cart",
                                          json={"user_id": user_id, "items": [{k: i[k] for k in CART_KEYS} for i in items]})
        except httpx.HTTPError as exc:
            raise ProblemError(503, "MANDATE_UNAVAILABLE", "Chưa kiểm được giỏ đã duyệt, thử lại sau",
                               headers={"Retry-After": "5"}) from exc
        if response.status_code in (404, 409):
            problem = response.json()
            raise ProblemError(409, problem["code"], problem["detail"])
        if not response.is_success:
            raise ProblemError(503, "MANDATE_UNAVAILABLE", "Chưa kiểm được giỏ đã duyệt, thử lại sau", headers={"Retry-After": "5"})


@lru_cache(maxsize=1)
def get_mandates() -> Mandates:
    s = DelegationSettings()
    return Mandates(ServiceClient(s.identity_url, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=3))


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    s = get_settings()
    return Catalog(ServiceClient(s.catalog_url, timeout=3),
                   ServiceClient(s.catalog_url, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=3))


@lru_cache(maxsize=1)
def get_payments() -> Payments:
    s = get_settings()
    return Payments(ServiceClient(s.payment_url, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=5))
