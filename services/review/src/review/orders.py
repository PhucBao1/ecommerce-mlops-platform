"""Hỏi cart-order đơn này của ai, đã giao chưa, có những sản phẩm nào."""

from functools import lru_cache

import httpx
from ecom_common.problems import ProblemError
from ecom_common.service_client import ServiceClient, ServiceToken

from review.settings import get_settings


class Orders:
    def __init__(self, http: ServiceClient):
        self._http = http

    def get(self, order_id: str) -> dict | None:
        try:
            response = self._http.request("GET", f"/v1/internal/orders/{order_id}/items")
            if response.status_code == 404:
                return None
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProblemError(503, "ORDERS_UNAVAILABLE", "Chưa kiểm tra được đơn hàng, thử lại sau",
                               headers={"Retry-After": "5"}) from exc
        return response.json()


@lru_cache(maxsize=1)
def get_orders() -> Orders:
    s = get_settings()
    return Orders(ServiceClient(s.cart_order_url, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=3))
