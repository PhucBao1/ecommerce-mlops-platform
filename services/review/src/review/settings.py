"""Cấu hình review — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class ReviewSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    review_database_url: str = "postgresql+psycopg://review:review@localhost:5432/review_db"
    schema_auto_register: bool = False
    cart_order_url: str = "http://cart-order:8000"
    svc_client_id: str = "svc-review"
    svc_client_secret: str = ""
    # Mỗi người, trên mọi sản phẩm
    max_reviews_per_hour: int = 10


@lru_cache(maxsize=1)
def get_settings() -> ReviewSettings:
    return ReviewSettings()
