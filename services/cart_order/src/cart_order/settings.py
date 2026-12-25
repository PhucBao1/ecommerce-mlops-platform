"""Cấu hình cart-order — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class OrderSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    order_database_url: str = "postgresql+psycopg://cart_order:cart_order@localhost:5432/order_db"
    schema_auto_register: bool = False
    catalog_url: str = "http://catalog:8000"
    payment_url: str = "http://payment-sim:8000"
    storefront_url: str = "http://shop.localhost"
    svc_client_id: str = "svc-cart-order"
    svc_client_secret: str = ""

    reservation_minutes: int = 15
    # C7: một người không giữ hàng bằng nhiều đơn chưa trả tiền
    max_open_orders: int = 3
    # Giả lập vận chuyển: CONFIRMED → SHIPPED → DELIVERED sau từng khoảng này; 0 = tắt
    auto_ship_seconds: int = 0
    # Shop có người bán thật thao tác: không tự gửi, trừ đơn của khách mô phỏng. Cách nhau dấu phẩy
    manual_ship_sellers: str = ""
    auto_deliver_seconds: int = 0
    # DELIVERED → COMPLETED khi khách không bấm "Đã nhận được hàng"; 0 = tắt
    auto_complete_seconds: int = 4 * 24 * 3600

    # Trả hàng (design doc returns 4.2)
    return_window_days: int = 15
    return_response_seconds: int = 2 * 24 * 3600  # người bán không trả lời thì tự duyệt
    return_send_seconds: int = 7 * 24 * 3600  # hạn khách gửi hàng, hạn người bán xác nhận, hạn khiếu nại
    # Shop không có người thao tác tự duyệt và tự nhận hàng trả sau khoảng này; 0 = tắt
    auto_return_seconds: int = 0

    @property
    def manual_sellers(self) -> list[str]:
        return [x for x in self.manual_ship_sellers.split(",") if x]


@lru_cache(maxsize=1)
def get_settings() -> OrderSettings:
    return OrderSettings()
