"""Đồ thị: `model` ↔ `tools` cho tới khi model trả lời xong hoặc hết số bước (agent-v2 4.2, 4.5).

Mọi thứ của riêng một lượt (token, chế độ, kết nối) đi qua `TurnContext`, LangGraph không ghi nó vào checkpoint.
"""

import contextvars
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.runtime import Runtime

from agent_api import tools
from agent_api.clients import ToolError
from agent_api.cost_guard import record_cost
from agent_api.metrics import TOKENS
from agent_api.settings import get_settings

TOOL_OUTPUT_TURNS = 3  # lượt cũ hơn thì bỏ kết quả tool khỏi prompt, câu trả lời vẫn còn


@dataclass
class TurnContext:
    user_id: str
    mode: int
    prompt: str
    llm: Any
    tools: tools.ToolContext


def _calls(message: AIMessage) -> list[dict]:
    """Cả lời gọi có JSON hỏng: API bắt mỗi lời gọi phải có một kết quả."""
    return [*message.tool_calls, *({"id": c["id"], "name": c["name"] or "", "args": None} for c in message.invalid_tool_calls)]


def _steps(messages: list[AnyMessage]) -> int:
    n = 0
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            break
        n += isinstance(m, AIMessage)
    return n


def for_model(messages: list[AnyMessage], turns: int) -> list[AnyMessage]:
    """`turns` lượt gần nhất. Lời gọi tool bị dở vì lượt trước chết giữa chừng được đóng lại."""
    starts = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    recent = starts[-TOOL_OUTPUT_TURNS] if len(starts) >= TOOL_OUTPUT_TURNS else 0
    first = starts[-turns] if len(starts) >= turns else 0
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    out: list[AnyMessage] = []
    for i, m in enumerate(messages[first:], first):
        if isinstance(m, ToolMessage) and i < recent:
            m = ToolMessage("[kết quả cũ đã lược]", tool_call_id=m.tool_call_id)
        out.append(m)
        if isinstance(m, AIMessage):
            out += [ToolMessage("Bị gián đoạn, chưa có kết quả.", tool_call_id=c["id"])
                    for c in _calls(m) if c["id"] not in answered]
    return out


def model_node(state: MessagesState, runtime: Runtime[TurnContext]) -> dict:
    ctx, s, write = runtime.context, get_settings(), get_stream_writer()
    last_step = _steps(state["messages"]) + 1 >= s.max_steps
    schemas = [t.schema() for t in tools.available(ctx.mode)]
    # Bước cuối: vẫn gửi danh sách tool để giữ prompt cache, nhưng bắt trả lời
    llm = ctx.llm.bind(tools=schemas, tool_choice="none" if last_step else "auto", user=ctx.user_id)
    full = None
    for chunk in llm.stream([SystemMessage(ctx.prompt), *for_model(state["messages"], s.history_turns)]):
        if text := chunk.text:
            write({"type": "text", "delta": text})
        full = chunk if full is None else full + chunk
    usage = full.usage_metadata or {}
    TOKENS.labels("input").inc(usage.get("input_tokens", 0))
    TOKENS.labels("cached").inc((usage.get("input_token_details") or {}).get("cache_read", 0))
    TOKENS.labels("output").inc(usage.get("output_tokens", 0))
    record_cost(ctx.user_id, full.response_metadata.get("cost_usd", 0))
    return {"messages": [AIMessage(content=full.text, id=full.id, tool_calls=full.tool_calls,
                                   invalid_tool_calls=full.invalid_tool_calls)]}


def _run_tool(ctx: TurnContext, call: dict) -> tuple[ToolMessage, dict]:
    done = {"type": "tool-end", "id": call["id"]}
    try:
        if call["args"] is None:
            raise ToolError("Tham số không phải JSON hợp lệ. Gọi lại một lần.", "INVALID_ARGS")
        result = tools.execute(ctx.tools, call["name"], call["args"], ctx.mode)
    except ToolError as exc:
        content = tools.as_data({"error": exc.code, "message": str(exc)})
        return ToolMessage(content, tool_call_id=call["id"], status="error"), {**done, "error": str(exc)}
    return ToolMessage(tools.as_data(result.data), tool_call_id=call["id"]), {**done, "output": result.summary, "sources": result.sources}


def tools_node(state: MessagesState, runtime: Runtime[TurnContext]) -> dict:
    write, calls = get_stream_writer(), _calls(state["messages"][-1])
    for call in calls:
        write({"type": "tool-start", "id": call["id"], "name": call["name"], "args": call["args"] or {}})
    with ThreadPoolExecutor(max_workers=4) as pool:
        # copy_context: span của từng tool vẫn nằm trong trace của lượt
        jobs = [pool.submit(contextvars.copy_context().run, _run_tool, runtime.context, call) for call in calls]
        results = [j.result() for j in jobs]
    for _, event in results:
        write(event)
    write({"type": "step-end"})
    return {"messages": [message for message, _ in results]}


def _next(state: MessagesState) -> str:
    return "tools" if _calls(state["messages"][-1]) else END


def build(checkpointer):
    graph = StateGraph(MessagesState, context_schema=TurnContext)
    graph.add_node("model", model_node)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", _next, ["tools", END])
    graph.add_edge("tools", "model")
    return graph.compile(checkpointer=checkpointer)
