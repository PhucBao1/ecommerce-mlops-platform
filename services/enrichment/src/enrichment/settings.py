"""Cấu hình enrichment — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class EnrichmentSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    enrichment_database_url: str = "postgresql+psycopg://enrichment:enrichment@localhost:5432/enrichment_db"
    taxonomy_dir: str = "configs/taxonomy"

    catalog_url: str = "http://catalog:8000"
    svc_client_id: str = "svc-enrichment"
    svc_client_secret: str = ""

    llm_gateway_url: str = "http://llm-gateway:4000"
    llm_gateway_key: str = ""
    llm_model: str = "chat-default"
    llm_timeout_seconds: float = 20
    llm_concurrency: int = 6

    # Tự ghi vào catalog: precision trên tập giữ riêng và số giá trị đã chấm phải đạt cả hai
    auto_write_min_precision: float = 0.90
    auto_write_min_scored: int = 100
    # Lô dừng khi khóa còn dưới phần này của ngân sách, chừa cho gợi ý khi người bán đăng hàng
    budget_reserve: float = 0.10
    batch_size: int = 50


@lru_cache(maxsize=1)
def get_settings() -> EnrichmentSettings:
    return EnrichmentSettings()
