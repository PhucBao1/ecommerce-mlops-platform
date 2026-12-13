"""Cấu hình chung đọc từ biến môi trường (thay cho `os.getenv` rải rác).

Tên biến môi trường giữ nguyên như code cũ (`REDIS_HOST`, `KAFKA_BOOTSTRAP_SERVERS`,
`OTEL_EXPORTER_OTLP_ENDPOINT`, `LOG_LEVEL`...) để không phải sửa compose.
"""

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CommonSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    env: str = "dev"
    log_level: str = "INFO"

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_password: str | None = None

    # Local: "broker:29092" | EC2 cluster: "kafka-1:9092,kafka-2:9092,kafka-3:9092"
    kafka_bootstrap_servers: str = "broker:29092"
    schema_registry_url: str = "http://schema-registry:8081"

    otel_exporter_otlp_endpoint: str = "http://jaeger:4317"

    @field_validator("redis_password", mode="before")
    @classmethod
    def _empty_password_is_none(cls, v):
        # REDIS_PASSWORD="" (CI) nghĩa là không đặt mật khẩu
        return v or None


def get_settings() -> CommonSettings:
    """Đọc lại env mỗi lần gọi — rẻ, và để test `monkeypatch.setenv` có tác dụng."""
    return CommonSettings()
