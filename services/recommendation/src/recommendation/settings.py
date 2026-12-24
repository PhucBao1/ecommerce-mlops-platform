"""Cấu hình recommendation — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class RecommendationSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False, protected_namespaces=())

    recsys_database_url: str = "postgresql+psycopg://recsys:recsys@localhost:5432/recsys_db"
    schema_auto_register: bool = False
    # Thư mục do `recsys.history.train` xuất: model.npz, items.json, metadata.json
    model_dir: str = "/app/model"
    publish_events: bool = True
    experiments_dir: str = "configs/experiments"
    activity_retention_days: int = 90


@lru_cache(maxsize=1)
def get_settings() -> RecommendationSettings:
    return RecommendationSettings()
