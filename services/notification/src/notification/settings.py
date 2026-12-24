"""Cấu hình notification — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class NotificationSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    notification_database_url: str = "postgresql+psycopg://notification:notification@localhost:5432/notification_db"
    identity_url: str = "http://identity:8000"
    storefront_url: str = "http://shop.localhost"
    svc_client_id: str = "svc-notification"
    svc_client_secret: str = ""

    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    email_from: str = "Ecom Shop <no-reply@shop.localhost>"
    # Consumer mới bật đọc lại từ đầu topic: event cũ hơn mức này không còn đáng báo
    max_event_age_hours: int = 24
    # Trình duyệt tự nối lại; mỗi lần nối lại BFF kiểm phiên lần nữa
    stream_seconds: int = 300
    max_streams_per_user: int = 5


@lru_cache(maxsize=1)
def get_settings() -> NotificationSettings:
    return NotificationSettings()
