"""
Agent gọi LLM qua llm-gateway (LiteLLM) bằng alias — US-0.6, design doc llm-gateway.

Test bằng mock, không cần gateway thật. Đã kiểm trên LiteLLM v1.110.4 thật (PR):
đổi `order`, 429 → deployment kế tiếp, key hết ngân sách → HTTP 422 `budget_exceeded`.
"""

import asyncio

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk

graph = pytest.importorskip("agent_api.graph", reason="thiếu dependency của agent_api")


@pytest.fixture
def gateway_env(monkeypatch):
    monkeypatch.delenv("LLM_VIA_GATEWAY", raising=False)
    monkeypatch.setenv("LLM_GATEWAY_URL", "http://llm-gateway:4000/")
    monkeypatch.setenv("LLM_GATEWAY_KEY", "sk-test")
    monkeypatch.setenv("AGENT_LLM_MODEL", "chat-default")


def test_us_0_6_default_is_gateway_alias(gateway_env):
    """AC1: agent chỉ biết alias — đổi model thật là việc của config gateway."""
    model, backend, model_id = graph._get_chat_model()
    assert backend == "gateway"
    assert model_id == "chat-default"
    assert model.model_name == "chat-default"
    assert model.openai_api_base == "http://llm-gateway:4000/v1"
    assert model.request_timeout is not None


def test_alias_from_env(gateway_env, monkeypatch):
    monkeypatch.setenv("AGENT_LLM_MODEL", "chat-cheap")
    assert graph._get_chat_model()[2] == "chat-cheap"


def test_rollback_flag_uses_legacy_backend(monkeypatch):
    monkeypatch.setenv("LLM_VIA_GATEWAY", "false")
    monkeypatch.setenv("AGENT_LLM_BACKEND", "ollama")
    assert graph._get_chat_model()[1] == "ollama"


@pytest.mark.parametrize(
    "message, expected",
    [
        # Thông điệp thật của LiteLLM v1.110.4 (key hết ngân sách, HTTP 422)
        ("Error code: 422 - {'error': {'message': 'Budget has been exceeded! Key=agent-buyer "
         "(sk-...abcd) Current cost: 5.01, Max budget: 5.0', 'type': 'budget_exceeded'}}", True),
        ("ExceededBudget: End User=u-1 over budget. Spend=0.6, Budget=0.5", True),
        ("Error code: 429 - rate limited", False),
        ("Connection refused", False),
    ],
)
def test_budget_exceeded_detection(message, expected):
    assert graph._is_budget_exceeded(Exception(message)) is expected


def test_end_user_sent_only_to_gateway():
    state = {"customer_id": "sub-123"}
    assert graph._end_user_kwargs("gateway", state) == {"user": "sub-123"}
    assert graph._end_user_kwargs("ollama", state) == {}
    assert graph._end_user_kwargs("gateway", {}) == {}


def test_gateway_cost_kept_from_usage_chunk(gateway_env):
    """LiteLLM gắn `usage.cost` vào chunk cuối; langchain-openai mặc định bỏ trường này."""
    model, _, _ = graph._get_chat_model()
    chunk = {
        "id": "c1", "object": "chat.completion.chunk", "model": "chat-default", "choices": [],
        "usage": {"prompt_tokens": 8, "completion_tokens": 11, "total_tokens": 19, "cost": 0.00013},
    }
    gen = model._convert_chunk_to_generation_chunk(chunk, AIMessageChunk, {})
    assert gen.message.response_metadata["litellm_cost_usd"] == pytest.approx(0.00013)
    assert gen.message.usage_metadata["output_tokens"] == 11


class _BudgetExceededModel:
    """Model giả: gateway trả 422 budget_exceeded ngay khi gọi."""

    def bind_tools(self, tools):
        return self

    async def astream(self, messages, config=None, **kwargs):
        raise RuntimeError("Error code: 422 - Budget has been exceeded! type budget_exceeded")
        yield  # pragma: no cover


def test_us_0_6_ac3_budget_exceeded_reaches_user(monkeypatch):
    """AC3: user thấy câu "đang bận, thử lại sau" và metric llm_budget_exceeded_total tăng."""
    monkeypatch.setattr(
        graph, "_get_chat_model", lambda: (_BudgetExceededModel(), "gateway", "chat-default")
    )
    before = graph.llm_budget_exceeded_total._value.get()
    g = graph.build_graph(rag_pipeline=None, checkpointer=None)

    async def run():
        return [
            ev async for ev in graph.run_graph_stream(
                customer_id="sub-1", message="xin chào shop", pref_context="",
                rag_pipeline=None, graph=g,
            )
        ]

    events = asyncio.run(run())
    done = events[-1]
    assert done["type"] == "done"
    assert done["full_response"] == graph.BUDGET_EXCEEDED_MESSAGE
    assert {"type": "token", "content": graph.BUDGET_EXCEEDED_MESSAGE} in events
    assert graph.llm_budget_exceeded_total._value.get() == before + 1


def test_node_reply_text_ignores_tool_calls():
    tool_msg = AIMessage(content="", tool_calls=[{"name": "search_products", "args": {}, "id": "1"}])
    assert graph._node_reply_text({"messages": [tool_msg]}) == ""
    assert graph._node_reply_text({"messages": [AIMessage(content="xin chào")]}) == "xin chào"
    assert graph._node_reply_text(None) == ""
