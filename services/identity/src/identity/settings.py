"""Cấu hình service identity — chỉ qua biến môi trường (ARCHITECTURE_V2 mục 16.2)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class IdentitySettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    # postgresql+psycopg://identity:<pw>@postgres-app:5432/identity_db
    identity_database_url: str = "postgresql+psycopg://identity:identity@localhost:5432/identity_db"
    db_pool_size: int = 5
    # Khóa HMAC của mandate: phát hiện ai đó sửa thẳng trong DB
    mandate_secret: str = Field(min_length=16)
    # Đọc email ở Keycloak cho notification
    svc_client_id: str = "svc-identity"
    svc_client_secret: str = ""


@lru_cache(maxsize=1)
def get_settings() -> IdentitySettings:
    return IdentitySettings()
