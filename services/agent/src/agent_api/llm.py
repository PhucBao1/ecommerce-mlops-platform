"""Gọi model qua LLM gateway bằng alias (ADR-0007)."""

from functools import lru_cache

from langchain_openai import ChatOpenAI

from agent_api.settings import get_settings


class GatewayChatModel(ChatOpenAI):
    """Giữ lại `usage.cost` LiteLLM gắn vào chunk cuối; langchain-openai bỏ trường lạ này."""

    def _convert_chunk_to_generation_chunk(self, chunk, *args, **kwargs):
        out = super()._convert_chunk_to_generation_chunk(chunk, *args, **kwargs)
        cost = (chunk.get("usage") or {}).get("cost") if isinstance(chunk, dict) else None
        if out is not None and cost is not None:
            out.message.response_metadata["cost_usd"] = float(cost)
        return out


@lru_cache(maxsize=1)
def get_llm() -> ChatOpenAI:
    s = get_settings()
    # Gateway đã thử lại; ở đây chỉ thử lại lỗi mạng tới gateway
    return GatewayChatModel(model=s.agent_llm_model, base_url=f"{s.llm_gateway_url.rstrip('/')}/v1", api_key=s.llm_gateway_key,
                            timeout=s.llm_timeout_seconds, max_tokens=s.llm_max_tokens, max_retries=1, stream_usage=True)


def is_budget_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "budget" in text and ("exceeded" in text or "over budget" in text)
