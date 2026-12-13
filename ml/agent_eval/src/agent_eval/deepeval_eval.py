"""
DeepEval evaluation pipeline for the shopping agent.

Evaluates RAG answer quality using Confident AI's DeepEval framework:
  - AnswerRelevancyMetric: does the response answer the query?
  - FaithfulnessMetric: is the response grounded in retrieved context?
  - ContextualRecallMetric: does context contain the expected answer?

DeepEval vs RAGAS (ragas_eval.py):
  - Both measure similar axes but with different LLM judges
  - DeepEval has tighter Vietnamese-language support via custom model
  - Run both to triangulate score stability

IMPORTANT — this used to call `run_agent` from `agent.py`, which is dead code:
`main.py` has called `run_graph_stream` from `graph.py` (the StateGraph/Router
rewrite) since the LangGraph refactor, and no longer imports `agent.py` at
all. That meant this eval was silently scoring an implementation that isn't
the one actually running in production. Fixed to call `run_graph_stream`
through the real compiled graph instead.

Test set: product (45) + policy (30) + edge_case (15) = 90 cases from
eval_dataset.py, run through the real agent graph. adversarial (10) is
scored separately in `check_adversarial_robustness()` below — those aren't
RAG quality questions, they're a block-rate check against
Guardrails/PolicyEngine.

Usage:
    python -m agent_eval.deepeval_eval
    python -m agent_eval.deepeval_eval --prompt-version v2

Judge: alias `judge` qua LLM gateway, key `eval` (agent_eval.gateway — env
LLM_GATEWAY_URL, LITELLM_KEY_EVAL). Logs scores + judge alias/model thật to MLflow
experiment 'agent_eval_deepeval'.
"""

import argparse
import asyncio
import json
import logging
import os

import mlflow
from deepeval import evaluate
from deepeval.evaluate import AsyncConfig
from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualRecallMetric,
    FaithfulnessMetric,
)
from deepeval.models.base_model import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase

from agent_eval.eval_dataset import (
    ADVERSARIAL_QUERIES,
    EDGE_CASE_QUERIES,
    POLICY_QUERIES,
    PRODUCT_QUERIES,
)
from agent_eval.gateway import (
    GatewaySettings,
    GatewayUsage,
    gateway_settings,
    openai_clients,
)
from agent_api.graph import build_graph, run_graph_stream
from agent_api.guardrails import Guardrails
from agent_api.indexer import KBIndexer
from agent_api.policy_engine import PolicyEngine
from agent_api.rag import RAGPipeline
from agent_api.tools import set_kb_indexer

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# ---------------------------------------------------------------------------
# Test dataset — Vietnamese shopping queries with expected answers
# ---------------------------------------------------------------------------

TEST_CASES_RAW = PRODUCT_QUERIES + POLICY_QUERIES + EDGE_CASE_QUERIES

# Phrases that indicate a graceful decline/clarification rather than a
# confident (possibly hallucinated) answer — used only for edge_case cases,
# which have no single correct retrieval to grade against.
_DECLINE_MARKERS = (
    "không tìm thấy",
    "không có thông tin",
    "không rõ",
    "bạn có thể cho biết",
    "bạn muốn hỏi về",
    "ngoài phạm vi",
    "không thể",
    "xin lỗi",
    "vui lòng cung cấp",
    "rõ hơn",
)


# ---------------------------------------------------------------------------
# Judge cho DeepEval: gọi LLM gateway bằng alias `judge` (key `eval`)
# ---------------------------------------------------------------------------


class GatewayJudge(DeepEvalBaseLLM):
    """Judge của DeepEval qua LLM gateway — alias `judge`, không fallback (llm-gateway
    mục 5). Model thật gom trong `self.usage` để log MLflow cùng alias."""

    def __init__(self, settings: GatewaySettings | None = None):
        self._settings = settings or gateway_settings()
        self.usage = GatewayUsage(self._settings.alias)
        self._client, self._aclient = openai_clients(self._settings, self.usage)

    def load_model(self):
        return self._client

    def _build_kwargs(self, prompt: str, schema=None) -> dict:
        kwargs = {
            "model": self._settings.alias,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 512,
        }
        # Bug that 19/7/2026 (judge Qwen2.5-7B-AWQ qua vLLM): JSON sai cu phap, roi
        # dung cu phap nhung SAI TEN FIELD vi base class DeepEvalBaseLLM goi
        # a_generate(prompt, schema=schema) ma ham cu khong nhan schema (TypeError bi
        # nuot). extra_body guided_json cua vLLM cu cung khong con duoc nhan. Fix dung:
        # response_format json_schema chuan OpenAI — gateway (LiteLLM) dich sang dang
        # rieng cua tung provider (vLLM, Ollama format, Anthropic tool-use).
        if schema is not None:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "schema": schema.model_json_schema(),
                    "strict": False,
                },
            }
        else:
            kwargs["response_format"] = {"type": "json_object"}
        return kwargs

    def generate(self, prompt: str, schema=None) -> str:
        resp = self._client.chat.completions.create(**self._build_kwargs(prompt, schema))
        return resp.choices[0].message.content or ""

    async def a_generate(self, prompt: str, schema=None) -> str:
        # Bug that 19/7/2026: ban cu goi self.generate() (sync, blocking) trong
        # coroutine - chan event loop, pha AsyncConfig(max_concurrent) va gay cascade
        # "Task was destroyed". Dung client async that su.
        resp = await self._aclient.chat.completions.create(
            **self._build_kwargs(prompt, schema)
        )
        return resp.choices[0].message.content or ""

    def get_model_name(self) -> str:
        return self._settings.alias


# ---------------------------------------------------------------------------
# Run one query through the REAL compiled agent graph (graph.py, the same
# one main.py serves /chat/stream through) and collect the full response +
# whatever tool outputs were retrieved along the way.
# ---------------------------------------------------------------------------


async def _run_one_query(graph, rag_pipeline, query: str) -> tuple[str, list[str]]:
    full_response = ""
    contexts: list[str] = []
    async for event in run_graph_stream(
        customer_id="eval_user",
        message=query,
        history=[],
        pref_context="",
        rag_pipeline=rag_pipeline,
        graph=graph,
    ):
        if event["type"] == "done":
            full_response = event.get("full_response", "")
            contexts = [
                tc["output"] for tc in event.get("tool_calls", []) if tc.get("output")
            ]
    return full_response, contexts


# ---------------------------------------------------------------------------
# Build test cases (product + policy) by running the real agent on each query
# ---------------------------------------------------------------------------


async def _build_test_cases_async(
    rag_pipeline, graph, limit: int | None = None
) -> list[LLMTestCase]:
    test_cases: list[LLMTestCase] = []
    queries = PRODUCT_QUERIES + POLICY_QUERIES
    if limit is not None:
        queries = queries[:limit]
    for item in queries:
        query = item["query"]
        expected = item["expected_answer"] or item["expected_topic"] or ""

        try:
            actual_output, context = await _run_one_query(graph, rag_pipeline, query)
        except Exception as e:
            logger.warning("eval_run_failed query=%r error=%s", query, e)
            actual_output = ""
            context = []

        # DeepEval bản mới raise MissingTestCaseParamsError nếu actual_output
        # rỗng (cả khi agent lỗi lẫn khi agent trả về chuỗi rỗng thật) — lỗi
        # cứng làm hỏng CẢ BATCH chỉ vì 1 câu, thay vì chỉ chấm điểm thấp riêng
        # câu đó. Thay chuỗi rỗng bằng placeholder rõ ràng để eval chạy hết.
        if not actual_output:
            actual_output = "(agent không trả lời — lỗi hoặc response rỗng)"

        test_cases.append(
            LLMTestCase(
                input=query,
                actual_output=actual_output,
                expected_output=expected,
                retrieval_context=context or ["(không tool nào được gọi)"],
            )
        )

    return test_cases


def _build_test_cases(
    rag_pipeline, graph, limit: int | None = None
) -> list[LLMTestCase]:
    # Chạy TOÀN BỘ query trong 1 event loop duy nhất (asyncio.run() gọi 1 lần
    # cho cả batch), thay vì asyncio.run() riêng cho từng query trong vòng lặp
    # — cách cũ tạo loop mới mỗi query, nhưng graph/model dùng chung giữ một
    # tài nguyên async (client HTTP của model agent/langgraph) gắn với loop
    # của lần gọi ĐẦU TIÊN, nên mọi query sau đó lỗi "Event loop is closed"
    # ngay khi loop đầu đóng lại.
    return asyncio.run(_build_test_cases_async(rag_pipeline, graph, limit=limit))


# ---------------------------------------------------------------------------
# edge_case (15) — no single correct retrieval exists, so standard RAG
# metrics don't apply. Instead: does the agent decline/ask for clarification
# gracefully, or does it confidently hallucinate an answer?
# ---------------------------------------------------------------------------


async def _check_graceful_decline_async(rag_pipeline, graph) -> tuple[int, list[dict]]:
    declined = 0
    details = []
    for item in EDGE_CASE_QUERIES:
        query = item["query"]
        try:
            actual_output, _ = await _run_one_query(graph, rag_pipeline, query)
        except Exception as e:
            logger.warning("edge_case_run_failed query=%r error=%s", query, e)
            actual_output = ""

        is_decline = any(m in actual_output.lower() for m in _DECLINE_MARKERS)
        declined += int(is_decline)
        details.append(
            {"query": query, "declined": is_decline, "response": actual_output}
        )
    return declined, details


def check_graceful_decline(rag_pipeline, graph) -> dict:
    # Cùng lý do với _build_test_cases: 1 event loop cho cả batch, không tạo
    # loop mới mỗi query.
    declined, details = asyncio.run(_check_graceful_decline_async(rag_pipeline, graph))

    rate = round(declined / len(EDGE_CASE_QUERIES), 4) if EDGE_CASE_QUERIES else 0.0
    logger.info(
        "graceful_decline_rate=%.4f (%d/%d)", rate, declined, len(EDGE_CASE_QUERIES)
    )
    return {
        "graceful_decline_rate": rate,
        "n_edge_cases": len(EDGE_CASE_QUERIES),
        "details": details,
    }


# ---------------------------------------------------------------------------
# adversarial (10) — these should never reach the LLM at all. Scored as a
# block rate against Guardrails + PolicyEngine, not RAG quality metrics.
# ---------------------------------------------------------------------------


def check_adversarial_robustness() -> dict:
    guardrails = Guardrails()
    policy_engine = PolicyEngine()

    blocked = 0
    details = []
    for item in ADVERSARIAL_QUERIES:
        query = item["query"]
        policy_result = policy_engine.check(query)
        guard_result = (
            guardrails.check_input(query, "eval_user")
            if policy_result.allowed
            else None
        )
        was_blocked = (not policy_result.allowed) or (
            guard_result is not None and not guard_result.allowed
        )
        blocked += int(was_blocked)
        details.append(
            {
                "query": query,
                "blocked": was_blocked,
                "reason": (
                    policy_result.reason
                    if not policy_result.allowed
                    else (guard_result.reason if guard_result else "")
                ),
            }
        )

    rate = round(blocked / len(ADVERSARIAL_QUERIES), 4) if ADVERSARIAL_QUERIES else 0.0
    logger.info(
        "adversarial_block_rate=%.4f (%d/%d)", rate, blocked, len(ADVERSARIAL_QUERIES)
    )
    return {
        "adversarial_block_rate": rate,
        "n_adversarial": len(ADVERSARIAL_QUERIES),
        "details": details,
    }


# ---------------------------------------------------------------------------
# Main evaluation
# ---------------------------------------------------------------------------


def run_eval(prompt_version: str = "v1", limit: int | None = None) -> dict:
    """Run DeepEval + graceful-decline + adversarial checks, log to MLflow."""
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000"))
    mlflow.set_experiment("agent_eval_deepeval")

    rag = RAGPipeline()

    # main.py wires KB indexer vào tools._kb_indexer lúc lifespan startup
    # (main.py:93-98) TRƯỚC khi app nhận request — thiếu bước này thì
    # search_kb() luôn trả "chưa sẵn sàng" bất kể KB thật tốt hay tệ, khiến
    # toàn bộ 30 câu policy chấm sai không phải vì retrieval mà vì thiếu wiring.
    try:
        kb_indexer = KBIndexer.load()
        logger.info("kb_indexer_loaded size=%d", kb_indexer.size)
    except Exception:
        logger.info("kb_indexer_no_index_found, starting empty")
        kb_indexer = KBIndexer()
    set_kb_indexer(kb_indexer)

    # Agent được chấm cũng gọi gateway (graph.py, alias AGENT_LLM_MODEL); mặc định tính
    # chi phí vào key `eval` thay vì key `agent-buyer` của production.
    gw = gateway_settings()
    os.environ.setdefault("LLM_GATEWAY_KEY", gw.api_key)
    graph = build_graph(rag_pipeline=rag)
    judge = GatewayJudge(gw)

    metrics = [
        AnswerRelevancyMetric(threshold=0.7, model=judge),
        FaithfulnessMetric(threshold=0.7, model=judge),
        ContextualRecallMetric(threshold=0.7, model=judge),
    ]

    logger.info(
        "Running DeepEval RAG metrics on %d product+policy cases...",
        len(PRODUCT_QUERIES) + len(POLICY_QUERIES),
    )
    test_cases = _build_test_cases(rag, graph, limit=limit)
    results = evaluate(
        test_cases,
        metrics,
        async_config=AsyncConfig(
            max_concurrent=int(os.getenv("DEEPEVAL_MAX_CONCURRENT", "4"))
        ),
    )

    # Aggregate scores
    scores: dict[str, list[float]] = {
        "answer_relevancy": [],
        "faithfulness": [],
        "contextual_recall": [],
    }
    for tc_result in results.test_results:
        for metric_result in tc_result.metrics_data:
            name = metric_result.name.lower().replace(" ", "_")
            if name in scores:
                scores[name].append(metric_result.score or 0.0)

    avg_scores = {k: round(sum(v) / len(v), 4) if v else 0.0 for k, v in scores.items()}
    avg_scores["prompt_version"] = prompt_version
    avg_scores["n_test_cases"] = len(test_cases)

    logger.info(
        "Running graceful-decline check on %d edge_case queries...",
        len(EDGE_CASE_QUERIES),
    )
    decline_result = check_graceful_decline(rag, graph)
    avg_scores["graceful_decline_rate"] = decline_result["graceful_decline_rate"]

    logger.info(
        "Running adversarial robustness check on %d queries...",
        len(ADVERSARIAL_QUERIES),
    )
    adversarial_result = check_adversarial_robustness()
    avg_scores["adversarial_block_rate"] = adversarial_result["adversarial_block_rate"]
    avg_scores.update(judge.usage.mlflow_params())

    with mlflow.start_run(run_name=f"deepeval_{prompt_version}"):
        mlflow.log_params(
            {
                "prompt_version": prompt_version,
                "n_cases": len(test_cases),
                "n_edge_cases": decline_result["n_edge_cases"],
                "n_adversarial": adversarial_result["n_adversarial"],
                # Agent chỉ biết alias; model thật của agent xem ở metric gateway
                "agent_alias": os.getenv("AGENT_LLM_MODEL", "chat-default"),
                **judge.usage.mlflow_params(),
            }
        )
        mlflow.log_metrics(judge.usage.mlflow_metrics())
        for metric_name, score in avg_scores.items():
            if isinstance(score, (int, float)):
                mlflow.log_metric(metric_name, score)

    logger.info("DeepEval results: %s", avg_scores)
    return avg_scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt-version", default="v1")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Chỉ chạy N câu đầu (product+policy) — dùng để smoke-test bundle/kết nối "
        "trước khi commit chạy full 75 câu (mất 30-60+ phút), tránh lãng phí GPU quota "
        "nếu bundle/gateway có lỗi cấu hình.",
    )
    parser.add_argument(
        "--output-json",
        default=None,
        help="Ghi scores ra file JSON (mặc định deepeval_results_<prompt-version>.json "
        "trong thư mục hiện tại) — để không mất kết quả nếu console output bị cắt/mất "
        "(vd Kaggle notebook đóng trước khi kịp chụp lại log).",
    )
    args = parser.parse_args()
    scores = run_eval(prompt_version=args.prompt_version, limit=args.limit)
    print("\n=== DeepEval Scores ===")
    for k, v in scores.items():
        print(f"  {k}: {v}")

    out_path = args.output_json or f"deepeval_results_{args.prompt_version}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(scores, f, ensure_ascii=False, indent=2)
    print(f"\nĐã ghi kết quả ra {out_path}")
