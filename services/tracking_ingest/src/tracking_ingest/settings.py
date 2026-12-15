from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Thư mục YAML thí nghiệm (configs/experiments), mount read-only vào container
    experiments_dir: str = "/app/configs/experiments"
    # Dev: đăng ký schema lúc chạy; production đăng ký ở bước deploy (events-and-outbox 4.4)
    schema_auto_register: bool = False
    # occurred_at của client bị kẹp vào ±5 phút quanh giờ server (design doc 4.1)
    max_clock_skew_seconds: int = 300


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
