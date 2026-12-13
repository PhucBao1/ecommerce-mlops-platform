"""
Client LLM cho eval: gọi LLM gateway (LiteLLM) bằng alias, key `eval` — design doc
llm-gateway mục 5, ADR-0007. Eval không biết model thật; gateway chọn theo config.

Env:
  LLM_GATEWAY_URL         mặc định http://llm-gateway:4000 (trong mạng compose).
                          Từ host: http://llm.localhost (Traefik, basicauth admin-auth).
  LITELLM_KEY_EVAL        virtual key `eval` (bootstrap_keys.py), bắt buộc.
  LLM_GATEWAY_BASIC_AUTH  "user:pass" của Traefik khi đi qua llm.localhost. Basic auth
                          chiếm header Authorization nên key đi bằng `x-litellm-api-key`
                          (đã kiểm trên LiteLLM v1.110.4).
  EVAL_JUDGE_ALIAS        mặc định `judge` (nhóm không fallback, mục 5).

Model thật lấy từ header `x-litellm-model-name` của từng response (body chỉ trả alias);
`GatewayUsage` gom lại để log MLflow cùng alias (EVAL_PLAN mục 1).
"""

import logging
import os
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

DEFAULT_GATEWAY_URL = "http://llm-gateway:4000"
DEFAULT_JUDGE_ALIAS = "judge"
_TIMEOUT_SECONDS = 120.0


@dataclass(frozen=True)
class GatewaySettings:
    base_url: str  # đã gồm /v1
    api_key: str
    alias: str
    basic_auth: tuple[str, str] | None = None

    @property
    def default_headers(self) -> dict[str, str]:
        if self.basic_auth is None:
            return {}
        return {"x-litellm-api-key": f"Bearer {self.api_key}"}


def gateway_settings(alias: str | None = None) -> GatewaySettings:
    api_key = os.getenv("LITELLM_KEY_EVAL", "")
    if not api_key:
        raise RuntimeError(
            "LITELLM_KEY_EVAL chưa được set — eval gọi LLM qua gateway bằng key `eval`"
        )
    basic_auth = None
    raw = os.getenv("LLM_GATEWAY_BASIC_AUTH", "")
    if raw:
        user, sep, password = raw.partition(":")
        if not sep:
            raise RuntimeError("LLM_GATEWAY_BASIC_AUTH phải có dạng user:pass")
        basic_auth = (user, password)
    return GatewaySettings(
        base_url=f"{os.getenv('LLM_GATEWAY_URL', DEFAULT_GATEWAY_URL).rstrip('/')}/v1",
        api_key=api_key,
        alias=alias or os.getenv("EVAL_JUDGE_ALIAS", DEFAULT_JUDGE_ALIAS),
        basic_auth=basic_auth,
    )


class GatewayUsage:
    """Gom model thật + số lần fallback từ header LiteLLM của mọi response."""

    def __init__(self, alias: str):
        self.alias = alias
        self.models: set[str] = set()
        self.fallbacks = 0
        self.responses = 0

    def record(self, headers) -> None:
        model = headers.get("x-litellm-model-name")
        if model is None:
            # Không phải response chat completion của LiteLLM (vd lỗi trước router)
            return
        self.responses += 1
        self.models.add(model)
        fallbacks = int(headers.get("x-litellm-attempted-fallbacks") or 0)
        if fallbacks:
            # Config gateway không cho `judge` fallback; nếu vẫn có thì số đo bị lẫn model
            self.fallbacks += fallbacks
            logger.warning(
                "judge_fallback alias=%s model=%s fallbacks=%d", self.alias, model, fallbacks
            )

    def on_response(self, response: httpx.Response) -> None:
        self.record(response.headers)

    async def aon_response(self, response: httpx.Response) -> None:
        self.record(response.headers)

    def mlflow_params(self, prefix: str = "judge") -> dict[str, str]:
        return {
            f"{prefix}_alias": self.alias,
            # Nhiều model = alias trỏ nhiều deployment trong một lần chạy, cần xem lại
            f"{prefix}_model": ",".join(sorted(self.models)) or "unknown",
        }

    def mlflow_metrics(self, prefix: str = "judge") -> dict[str, int]:
        return {f"{prefix}_responses": self.responses, f"{prefix}_fallbacks": self.fallbacks}


def http_clients(
    settings: GatewaySettings, usage: GatewayUsage
) -> tuple[httpx.Client, httpx.AsyncClient]:
    auth = httpx.BasicAuth(*settings.basic_auth) if settings.basic_auth else None
    timeout = httpx.Timeout(_TIMEOUT_SECONDS)
    return (
        httpx.Client(
            auth=auth, timeout=timeout, event_hooks={"response": [usage.on_response]}
        ),
        httpx.AsyncClient(
            auth=auth, timeout=timeout, event_hooks={"response": [usage.aon_response]}
        ),
    )


def openai_clients(settings: GatewaySettings, usage: GatewayUsage):
    """(OpenAI, AsyncOpenAI) trỏ gateway — dùng cho judge của DeepEval."""
    from openai import AsyncOpenAI, OpenAI

    sync_http, async_http = http_clients(settings, usage)
    common = {
        "base_url": settings.base_url,
        "api_key": settings.api_key,
        "default_headers": settings.default_headers,
        # Gateway đã retry trong deployment; client chỉ thử lại lỗi mạng tới gateway
        "max_retries": 1,
    }
    return (
        OpenAI(http_client=sync_http, **common),
        AsyncOpenAI(http_client=async_http, **common),
    )


def langchain_chat(settings: GatewaySettings, usage: GatewayUsage, **kwargs):
    """ChatOpenAI trỏ gateway — dùng cho judge của RAGAS (LangchainLLMWrapper)."""
    from langchain_openai import ChatOpenAI

    sync_http, async_http = http_clients(settings, usage)
    return ChatOpenAI(
        model=settings.alias,
        base_url=settings.base_url,
        api_key=settings.api_key,
        default_headers=settings.default_headers,
        http_client=sync_http,
        http_async_client=async_http,
        max_retries=1,
        **kwargs,
    )
