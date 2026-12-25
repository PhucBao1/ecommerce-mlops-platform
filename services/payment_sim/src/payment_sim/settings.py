"""Cấu hình payment-sim — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class PaymentSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    payment_database_url: str = "postgresql+psycopg://payment:payment@localhost:5432/payment_db"
    schema_auto_register: bool = False
    # Địa chỉ trình duyệt mở được, và địa chỉ nội bộ "cổng" gọi IPN về
    public_base_url: str = "http://pay.localhost"
    internal_base_url: str = "http://localhost:8000"
    # return_url chỉ được trỏ về các origin này (chống chuyển hướng tùy ý)
    allowed_return_origins: list[str] = ["http://shop.localhost", "http://localhost:3000"]
    # Không có giá trị mặc định: thiếu secret thì service không chạy
    sim_signing_secret: str = Field(min_length=16)

    # Phí sàn, phần vạn: 500 = 5%
    platform_fee_bps: int = Field(default=500, ge=0, le=10_000)
    reconcile_seconds: int = Field(default=3600, gt=0)

    # Chaos (design doc 4.4)
    sim_fail_rate: float = Field(default=0, ge=0, le=1)
    sim_latency_ms: int = Field(default=0, ge=0)
    sim_duplicate_ipn_rate: float = Field(default=0, ge=0, le=1)
    sim_drop_ipn_rate: float = Field(default=0, ge=0, le=1)
    sim_auto_pay: bool = False
    sim_payout_fail_rate: float = Field(default=0, ge=0, le=1)


@lru_cache(maxsize=1)
def get_settings() -> PaymentSettings:
    return PaymentSettings()
