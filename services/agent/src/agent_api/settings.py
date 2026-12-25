"""Cấu hình agent — chỉ qua biến môi trường."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    agent_database_url: str = "postgresql+psycopg://agent:agent@localhost:5432/agent_db"

    llm_gateway_url: str = "http://llm-gateway:4000"
    llm_gateway_key: str = ""
    agent_llm_model: str = "chat-default"
    llm_timeout_seconds: float = 60
    llm_max_tokens: int = 700

    # Đổi token của khách lấy token hẹp cho từng service (identity-and-auth 4.3)
    kc_client_secret_agent_buyer: str = ""
    search_url: str = "http://search:8000"
    catalog_url: str = "http://catalog:8000"
    review_url: str = "http://review:8000"
    recommendation_url: str = "http://recommendation:8000"
    cart_order_url: str = "http://cart-order:8000"
    identity_url: str = "http://identity:8000"

    policy_dir: str = "kb-docs/policies"
    embedding_model_dir: str = "data/models/multilingual-e5-small"
    embedding_threads: int = 1

    agent_prompt_version: str = "v4"
    max_steps: int = 8  # số lần gọi model mỗi lượt (A8)
    history_turns: int = 10
    # Tắt là chỉ còn chế độ tư vấn, kể cả khi khách đã bật chế độ cao hơn
    agent_write_tools_enabled: bool = False
    schema_auto_register: bool = False
    max_concurrent_turns: int = 16
    messages_per_minute: int = 20
    user_daily_budget_usd: float = 0.10
    global_daily_budget_usd: float = 0.50


@lru_cache(maxsize=1)
def get_settings() -> AgentSettings:
    return AgentSettings()
