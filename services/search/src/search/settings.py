"""Cấu hình service search — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class SearchSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    search_database_url: str = "postgresql+psycopg://search:search@localhost:5432/search_db"
    embedding_model_dir: str = "data/models/multilingual-e5-small"
    embedding_threads: int = 2
    terms_file: str = "configs/search/vi_en_terms.yaml"
    result_cache_ttl: int = 60
    default_ranker: str = "hybrid-v1"
    experiments_dir: str = "configs/experiments"
    # Tắt được khi chạy không có Kafka (test, đo offline)
    publish_events: bool = True
    schema_auto_register: bool = False


@lru_cache(maxsize=1)
def get_settings() -> SearchSettings:
    return SearchSettings()
