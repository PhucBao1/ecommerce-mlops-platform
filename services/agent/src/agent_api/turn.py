"""Một lượt trả lời: chạy đồ thị, phát stream, lưu lại."""

import contextvars
import logging
import queue
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone

from ecom_common.problems import ProblemError
from langchain_core.messages import HumanMessage
from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session

from agent_api import prompt_registry
from agent_api.clients import CustomerApi, ToolError
from agent_api.db import db
from agent_api.graph import TurnContext
from agent_api.llm import is_budget_error
from agent_api.metrics import FIRST_TEXT, TURN_SECONDS, TURNS
from agent_api.models import Conversation, Message
from agent_api.settings import get_settings
from agent_api.stream import MessageBuilder
from agent_api.tools import ToolContext

logger = logging.getLogger(__name__)
BUSY = timedelta(minutes=3)
KEEP_WITH_CONSENT, KEEP_WITHOUT = timedelta(days=30), timedelta(hours=24)  # DATA_PRIVACY mục 4
MAX_CARDS = 6
PRODUCT_LINK = re.compile(r"\]\(/p/([A-Za-z0-9_-]{1,40})\)")
MODES = {1: "chỉ tư vấn", 2: "làm theo chỉ dẫn, khách duyệt từng việc", 3: "chọn hộ, khách duyệt cả giỏ",
         4: "mua trong hạn mức khách đã duyệt"}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def now() -> datetime:
    return datetime.now(timezone.utc)


def claim(session: Session, conversation_id: str) -> None:
    """Hai tab cùng gửi vào một hội thoại: tab sau nhận 409 thay vì làm rối lịch sử."""
    taken = session.execute(update(Conversation).where(
        Conversation.id == conversation_id, or_(Conversation.busy_until.is_(None), Conversation.busy_until < func.now()))
        .values(busy_until=now() + BUSY)).rowcount
    if not taken:
        raise ProblemError(409, "CONVERSATION_BUSY", "Trợ lý đang trả lời câu trước, chờ một chút nhé")


def system_prompt(mode: int) -> str:
    # Phần thay đổi để cuối: phần đầu giống nhau giữa các lượt nên được prompt cache
    text = prompt_registry.get_text(prompt_registry.get_active())
    return f"{text}\n\nHôm nay: {now():%Y-%m-%d}. Chế độ hiện tại: {mode} ({MODES[mode]})."


def product_cards(api: CustomerApi, text: str) -> list[dict]:
    """Thẻ cho đúng những sản phẩm câu trả lời nhắc tới, giá lấy lại từ catalog lúc này. ID bịa thì không có thẻ."""
    ids = list(dict.fromkeys(PRODUCT_LINK.findall(text)))[:MAX_CARDS]
    if not ids:
        return []
    try:
        found = {p["id"]: p for p in api.call("catalog", "GET", "/v1/products", params={"ids": ",".join(ids)})["items"]}
    except ToolError:
        return []
    keys = ("id", "title", "brand", "thumbnail_url", "price_cents", "default_variant_id", "rating_avg", "rating_count")
    return [{k: found[i][k] for k in keys} for i in ids if i in found]


def _events(out: MessageBuilder, events: Iterator[dict], started: float) -> Iterator[str]:
    first = True
    for e in events:
        if e["type"] == "text":
            if first:
                first = False
                FIRST_TEXT.observe(time.monotonic() - started)
            yield from out.text_delta(e["delta"])
        elif e["type"] == "tool-start":
            yield from out.tool_start(e["id"], e["name"], e["args"])
        elif e["type"] == "tool-end":
            yield from out.tool_end(e["id"], e.get("output"), e.get("error"))
            for s in e.get("sources", ()):
                yield from out.source(s["id"], s["title"])
        elif e["type"] == "step-end":
            yield from out.end_step()


def run(graph, conversation_id: str, user_id: str, text: str, tool_context: ToolContext, llm) -> Iterator[str]:
    started, out, outcome = time.monotonic(), MessageBuilder(new_id("msg")), "ok"
    keep = KEEP_WITHOUT
    yield from out.start()
    try:
        api = tool_context.api
        mode = api.mode()
        context = TurnContext(user_id, mode, system_prompt(mode), llm, tool_context)
        config = {"configurable": {"thread_id": conversation_id}, "recursion_limit": 4 * get_settings().max_steps}
        yield from _events(out, graph.stream({"messages": [HumanMessage(text)]}, config, context=context, stream_mode="custom"), started)
        if cards := product_cards(api, out.text):
            yield from out.data("products", cards)
        if api.remembers():
            keep = KEEP_WITH_CONSENT
        yield from out.finish()
    except Exception as exc:
        outcome = "budget" if is_budget_error(exc) else "error"
        # Nội dung lỗi có thể kèm tin nhắn của khách, nên chỉ ghi loại lỗi
        logger.error("turn_failed", extra={"conversation_id": conversation_id, "error": type(exc).__name__, "outcome": outcome})
        yield from out.error("Trợ lý đang quá tải, bạn thử lại sau ít phút nhé." if outcome == "budget"
                             else "Trợ lý gặp lỗi, bạn thử gửi lại nhé.")
        yield from out.finish("error")
    finally:
        _save(conversation_id, out, keep)
        TURNS.labels(outcome).inc()
        TURN_SECONDS.observe(time.monotonic() - started)


def _save(conversation_id: str, out: MessageBuilder, keep: timedelta) -> None:
    with db.factory() as session, session.begin():
        if out.parts:
            session.add(Message(id=out.id, conversation_id=conversation_id, role="assistant", parts=out.parts))
        session.execute(update(Conversation).where(Conversation.id == conversation_id)
                        .values(busy_until=None, retain_until=now() + keep))


_slots = threading.BoundedSemaphore(get_settings().max_concurrent_turns)


def in_background(session: Session, chunks: Callable[[], Iterator[str]]) -> Iterator[str]:
    """Commit `session` rồi chạy lượt ở luồng riêng: khách đóng trang giữa chừng thì câu trả lời vẫn được làm
    xong và lưu lại."""
    if not _slots.acquire(blocking=False):
        raise ProblemError(503, "ASSISTANT_BUSY", "Trợ lý đang quá tải, bạn thử lại sau nhé", headers={"Retry-After": "10"})
    try:
        session.commit()
    except Exception:
        _slots.release()
        raise
    out: queue.SimpleQueue[str | None] = queue.SimpleQueue()

    def work() -> None:
        try:
            for chunk in chunks():
                out.put(chunk)
        except Exception:
            logger.exception("turn_crashed")
        finally:
            _slots.release()
            out.put(None)

    threading.Thread(target=contextvars.copy_context().run, args=(work,), name="turn", daemon=True).start()
    return iter(out.get, None)

