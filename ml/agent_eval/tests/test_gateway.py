"""
Eval gọi LLM qua llm-gateway bằng alias `judge`, key `eval` — design doc llm-gateway
mục 5, US-0.6. Test bằng mock transport, không gọi LLM thật.

Hành vi header đã kiểm trên LiteLLM v1.110.4 thật (14/12/2026): `Authorization: Basic`
(Traefik) + `x-litellm-api-key` → 200; model thật nằm ở header `x-litellm-model-name`,
body chỉ trả alias.
"""

import base64
import json
from pathlib import Path

import httpx
import pytest
import yaml

from agent_eval import gateway

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def eval_env(monkeypatch):
    for name in ("LLM_GATEWAY_URL", "LLM_GATEWAY_BASIC_AUTH", "EVAL_JUDGE_ALIAS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LITELLM_KEY_EVAL", "sk-eval-test")


def _litellm_response(request: httpx.Request, model="anthropic/claude-haiku", fallbacks="0"):
    return httpx.Response(
        200,
        headers={
            "x-litellm-model-name": model,
            "x-litellm-model-group": "judge",
            "x-litellm-attempted-fallbacks": fallbacks,
        },
        json={
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 0,
            "model": json.loads(request.content)["model"],
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": '{"verdict": "yes"}'},
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    )


def test_us_0_6_default_settings_use_judge_alias(eval_env):
    """Eval chỉ biết alias `judge` + key `eval`; mặc định gọi gateway trong mạng compose."""
    s = gateway.gateway_settings()
    assert s.base_url == "http://llm-gateway:4000/v1"
    assert s.api_key == "sk-eval-test"
    assert s.alias == "judge"
    assert s.basic_auth is None
    assert s.default_headers == {}


def test_url_and_alias_from_env(eval_env, monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_URL", "http://llm.localhost/")
    monkeypatch.setenv("EVAL_JUDGE_ALIAS", "judge-v2")
    s = gateway.gateway_settings()
    assert s.base_url == "http://llm.localhost/v1"
    assert s.alias == "judge-v2"
    assert gateway.gateway_settings(alias="chat-cheap").alias == "chat-cheap"


def test_missing_eval_key_fails_fast(eval_env, monkeypatch):
    monkeypatch.delenv("LITELLM_KEY_EVAL")
    with pytest.raises(RuntimeError, match="LITELLM_KEY_EVAL"):
        gateway.gateway_settings()


def test_basic_auth_moves_key_to_litellm_header(eval_env, monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_BASIC_AUTH", "admin:p:w")
    s = gateway.gateway_settings()
    assert s.basic_auth == ("admin", "p:w")
    assert s.default_headers == {"x-litellm-api-key": "Bearer sk-eval-test"}


def test_basic_auth_requires_user_pass(eval_env, monkeypatch):
    monkeypatch.setenv("LLM_GATEWAY_BASIC_AUTH", "admin")
    with pytest.raises(RuntimeError, match="user:pass"):
        gateway.gateway_settings()


@pytest.mark.parametrize("basic", [None, "admin:secret"])
def test_openai_client_calls_alias_and_records_real_model(eval_env, monkeypatch, basic):
    if basic:
        monkeypatch.setenv("LLM_GATEWAY_BASIC_AUTH", basic)
    s = gateway.gateway_settings()
    usage = gateway.GatewayUsage(s.alias)
    client, _ = gateway.openai_clients(s, usage)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        return _litellm_response(request)

    client._client._transport = httpx.MockTransport(handler)
    resp = client.chat.completions.create(
        model=s.alias, messages=[{"role": "user", "content": "x"}]
    )

    assert seen["url"] == "http://llm-gateway:4000/v1/chat/completions"
    assert resp.model == "judge"
    if basic:
        token = base64.b64encode(basic.encode()).decode()
        assert seen["headers"]["authorization"] == f"Basic {token}"
        assert seen["headers"]["x-litellm-api-key"] == "Bearer sk-eval-test"
    else:
        assert seen["headers"]["authorization"] == "Bearer sk-eval-test"
    assert usage.mlflow_params() == {
        "judge_alias": "judge",
        "judge_model": "anthropic/claude-haiku",
    }
    assert usage.mlflow_metrics() == {"judge_responses": 1, "judge_fallbacks": 0}


def test_async_client_records_usage(eval_env):
    import asyncio

    s = gateway.gateway_settings()
    usage = gateway.GatewayUsage(s.alias)
    _, aclient = gateway.openai_clients(s, usage)
    aclient._client._transport = httpx.MockTransport(
        lambda r: _litellm_response(r, model="ollama_chat/qwen2.5:3b")
    )
    asyncio.run(
        aclient.chat.completions.create(
            model=s.alias, messages=[{"role": "user", "content": "x"}]
        )
    )
    assert usage.models == {"ollama_chat/qwen2.5:3b"}


def test_usage_flags_fallback_and_ignores_non_litellm_responses():
    usage = gateway.GatewayUsage("judge")
    usage.record({"content-type": "application/json"})
    assert usage.mlflow_params()["judge_model"] == "unknown"
    usage.record({"x-litellm-model-name": "b", "x-litellm-attempted-fallbacks": "1"})
    usage.record({"x-litellm-model-name": "a"})
    assert usage.mlflow_params()["judge_model"] == "a,b"
    assert usage.mlflow_metrics() == {"judge_responses": 2, "judge_fallbacks": 1}


def test_langchain_judge_points_to_gateway(eval_env):
    pytest.importorskip("langchain_openai")
    s = gateway.gateway_settings()
    chat = gateway.langchain_chat(s, gateway.GatewayUsage(s.alias), temperature=0.0)
    assert chat.model_name == "judge"
    assert chat.openai_api_base == "http://llm-gateway:4000/v1"
    assert chat.http_client is not None and chat.http_async_client is not None


@pytest.mark.parametrize("config", ["config.yaml", "config.aws.yaml", "config.openai.yaml"])
def test_judge_has_no_fallback(config):
    """llm-gateway mục 5: fallback ngầm sang model khác làm lẫn số đo eval."""
    cfg = yaml.safe_load((REPO_ROOT / "deploy/llm-gateway" / config).read_text())
    judge = [m for m in cfg["model_list"] if m["model_name"] == "judge"]
    assert judge, "thiếu alias judge"
    # Nhiều deployment trong nhóm judge phải cùng một model thật
    assert len({m["litellm_params"]["model"] for m in judge}) == 1
    for section in ("litellm_settings", "router_settings"):
        settings = cfg.get(section) or {}
        assert "default_fallbacks" not in settings
        for key in ("fallbacks", "context_window_fallbacks", "content_policy_fallbacks"):
            for rule in settings.get(key) or []:
                assert "judge" not in rule, f"{config}: {section}.{key} có judge"
