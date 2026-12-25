"""Cấu hình service catalog — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class CatalogSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    catalog_database_url: str = "postgresql+psycopg://catalog:catalog@localhost:5432/catalog_db"
    product_cache_ttl: int = 60
    category_labels_file: str = "configs/data/category_labels_vi.yaml"
    image_hosts: str = "m.media-amazon.com"
    schema_auto_register: bool = False


@lru_cache(maxsize=1)
def get_settings() -> CatalogSettings:
    return CatalogSettings()
