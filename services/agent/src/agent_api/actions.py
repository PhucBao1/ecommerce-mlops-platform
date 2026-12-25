"""Hành động ghi: đề xuất, khách duyệt, thực hiện (agent-v2 4.2).

Chỉ `decide()` chuyển được một hành động khỏi `PENDING`, và nó chỉ được gọi từ endpoint nhận phiên của khách.
Dòng `pending_actions` được ghi trước khi gọi API nghiệp vụ, và `Idempotency-Key` suy từ mã hành động, nên bấm
hai lần hay chết giữa chừng rồi làm lại đều chỉ có tác dụng một lần.
"""

import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from ecom_common.problems import ProblemError, not_found
from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agent_api.clients import CLIENT_ID, ToolError
from agent_api.db import db
from agent_api.guardrails import clean_external
from agent_api.metrics import ACTIONS, DECISION_SECONDS, TOOL_CALLS
from agent_api.models import Action, Message

logger = logging.getLogger(__name__)
LIFETIME = timedelta(minutes=10)
MAX_PENDING = 3
OPEN = ("PENDING", "APPROVED")
UNKNOWN = "Chưa rõ việc này đã xong hay chưa. Hãy xem lại giỏ hoặc đơn trước khi thử lại."
OUTCOMES = {
    "REJECTED": "Khách từ chối. Không đề xuất lại việc này.",
    "EXPIRED": "Quá 10 phút khách chưa duyệt nên việc này bị hủy.",
    "CANCELLED": "Khách nhắn tin mới trước khi duyệt nên việc này bị hủy, chưa được thực hiện.",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(tool: str, args: dict) -> str:
    return hashlib.sha256(json.dumps([tool, args], sort_keys=True).encode()).hexdigest()


def idempotency_key(action_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ecom:agent-action:{action_id}"))


def card(a: Action) -> dict:
    """Dữ liệu cho thẻ duyệt ở giao diện."""
    done = a.result or {}
    out = {"id": a.id, "tool": a.tool, "status": a.status, "preview": a.preview, "mandate_id": a.mandate_id,
           "expires_at": a.expires_at.isoformat(), "order_id": done.get("order_id")}
    return out | ({"error": done["message"]} if a.status == "FAILED" else {})


def _emit(session: Session, a: Action, event: str, actor: Actor, **extra) -> None:
    payload = {"action_id": a.id, "conversation_id": a.conversation_id, "tool": a.tool, "mode": a.mode,
               "mandate_id": a.mandate_id, **extra}
    add_event(session, build_envelope(f"agent.action.{event}.v1", payload, producer="agent", actor=actor, user_id=a.user_id), key=a.id)


def _agent(a: Action) -> Actor:
    return Actor(type="agent", id=CLIENT_ID, on_behalf_of=a.user_id)


def _move(a: Action, status: str) -> None:
    a.status = status
    ACTIONS.labels(a.tool, status).inc()


def _refuse(session: Session, a: Action, status: str, actor: Actor) -> None:
    _move(a, status)
    a.decided_at = _now()
    reason = {"REJECTED": "USER", "EXPIRED": "EXPIRED", "CANCELLED": "SUPERSEDED"}[status]
    _emit(session, a, "rejected", actor, reason=reason)


def propose(ctx, call_id: str, tool, args) -> Action:
    """Ghi lại việc agent muốn làm. Trạng thái `PENDING`: chờ khách; `APPROVED`: chế độ này không cần duyệt."""
    values, target = args.model_dump(), tool.target(args)
    with db.factory() as session:
        existing = session.scalar(select(Action).where(Action.message_id == ctx.message_id, Action.tool_call_id == call_id))
        if existing:
            return existing
        turn = select(Action).where(Action.message_id == ctx.message_id)
        if session.scalar(turn.where(Action.tool == tool.name, Action.target == target, Action.status == "REJECTED").limit(1)):
            raise ToolError("Khách vừa từ chối việc này trong lượt này. Không đề xuất lại, hãy hỏi khách muốn gì.", "REJECTED_BY_USER")
        if session.scalar(select(func.count()).select_from(turn.where(Action.status == "PENDING").subquery())) >= MAX_PENDING:
            raise ToolError(f"Đã có {MAX_PENDING} việc chờ khách duyệt. Dừng lại, chờ khách quyết.", "TOO_MANY_PENDING")
    # Ngoài transaction: bước này gọi API để lấy tên, giá cho thẻ duyệt
    preview, mandate_id = tool.preview(ctx.tools, args)
    if tool.name == "checkout":
        _check_leftovers(ctx, call_id, tool, values, preview["items"])
    waiting = tool.needs_approval(ctx.mode)
    with db.factory() as session, session.begin():
        a = Action(id=f"act_{uuid.uuid4().hex}", conversation_id=ctx.conversation_id, message_id=ctx.message_id,
                   tool_call_id=call_id, user_id=ctx.user_id, tool=tool.name, args=values, args_hash=_hash(tool.name, values),
                   target=target, preview=preview, mode=ctx.mode, mandate_id=mandate_id, expires_at=_now() + LIFETIME)
        _move(a, "PENDING" if waiting else "APPROVED")
        session.add(a)
        if waiting:
            _emit(session, a, "proposed", _agent(a), args_summary=json.dumps(values), user_connected=ctx.connected(),
                  expires_at=a.expires_at)
    return a


def _check_leftovers(ctx, call_id: str, tool, values: dict, items: list[dict]) -> None:
    """Đặt đơn là đặt cả giỏ. Món agent không tự thêm trong hội thoại này thì phải hỏi khách ở một lượt TRƯỚC đã.

    Không dựa vào `variant_ids` model khai: model từng hỏi khách rồi tự khai thêm món cũ và đặt luôn trong cùng lượt.
    """
    with db.factory() as session, session.begin():
        rows = session.scalars(select(Action).where(Action.conversation_id == ctx.conversation_id)).all()
        added = {a.args["variant_id"] for a in rows if a.tool == "add_to_cart" and a.status == "EXECUTED"}
        asked = {v for a in rows if a.tool == "checkout" and a.message_id != ctx.message_id and a.status == "FAILED"
                 for v in a.preview.get("leftovers", ())}
        wanted = set(values["variant_ids"])
        left = [i for i in items if i["variant_id"] not in wanted or i["variant_id"] not in added | asked]
        if not left:
            return
        message = ("Chưa đặt đơn. Giỏ có món bạn không thêm trong hội thoại này: " + clean_external("; ".join(i["title"][:80] for i in left), 300)
                   + ". Hỏi khách mua luôn hay bỏ ra, rồi DỪNG chờ khách trả lời.")
        a = Action(id=f"act_{uuid.uuid4().hex}", conversation_id=ctx.conversation_id, message_id=ctx.message_id, tool_call_id=call_id,
                   user_id=ctx.user_id, tool=tool.name, args=values, args_hash=_hash(tool.name, values), target="order",
                   preview={"leftovers": [i["variant_id"] for i in left]}, mode=ctx.mode, mandate_id=None, expires_at=_now(),
                   result={"error": "CART_HAS_OTHER_ITEMS", "message": message})
        _move(a, "FAILED")
        session.add(a)
    raise ToolError(message, "CART_HAS_OTHER_ITEMS")


def owned(session: Session, action_id: str, user_id: str) -> Action:
    a = session.get(Action, action_id)
    if a is None or a.user_id != user_id:
        raise not_found("hành động")
    return a


def decide(session: Session, action_id: str, approved: bool) -> Action:
    """Khách bấm Duyệt hoặc Từ chối. Caller đã kiểm chủ sở hữu và đang giữ lượt của hội thoại.

    Đã quyết rồi mà bấm lại cùng nút thì trả trạng thái hiện tại, để làm tiếp phần còn dở nếu có.
    """
    a = session.scalar(select(Action).where(Action.id == action_id).with_for_update().execution_options(populate_existing=True))
    if a.status == "PENDING":
        user = Actor(type="user", id=a.user_id)
        if a.expires_at <= _now():
            _refuse(session, a, "EXPIRED", Actor(type="system", id="agent"))
        elif not approved:
            _refuse(session, a, "REJECTED", user)
        elif a.args_hash != _hash(a.tool, a.args):
            raise ProblemError(409, "ACTION_TAMPERED", "Nội dung hành động đã bị thay đổi, vui lòng yêu cầu lại")
        else:
            _move(a, "APPROVED")
            a.decided_at = _now()
            _emit(session, a, "approved", user)
        DECISION_SECONDS.observe((a.decided_at - a.created_at).total_seconds())
    elif approved != (a.status in ("APPROVED", "EXECUTED", "FAILED")) and a.status != "EXPIRED":
        raise ProblemError(409, "ACTION_ALREADY_DECIDED", "Việc này đã được quyết định trước đó")
    return a


def execute(tool_context, action_id: str) -> Action:
    """Gọi API nghiệp vụ cho hành động đã `APPROVED`; các trạng thái khác thì không làm gì."""
    from agent_api.tools import TOOLS

    with db.factory() as session:
        a = session.get(Action, action_id)
    if a.status != "APPROVED":
        return a
    tool, error, code, result = TOOLS[a.tool], None, None, None
    try:
        result = tool.run(tool_context, tool.args.model_validate(a.args), a).data
    except ToolError as exc:
        error, code = str(exc), exc.code
        if exc.uncertain:
            error = UNKNOWN
    except Exception:
        logger.exception("action_failed", extra={"action_id": a.id, "tool": a.tool})
        error, code = UNKNOWN, "INTERNAL"
    TOOL_CALLS.labels(a.tool, code.lower() if code else "ok").inc()
    with db.factory() as session, session.begin():
        a = session.scalar(select(Action).where(Action.id == action_id).with_for_update())
        if a.status == "APPROVED":
            _move(a, "FAILED" if error else "EXECUTED")
            a.result = {"error": code, "message": error} if error else result
            _emit(session, a, "executed", _agent(a), args_summary=json.dumps(a.args), succeeded=error is None, error_code=code,
                  order_id=(a.result or {}).get("order_id") or a.args.get("order_id"))
    return a


def for_model(a: Action) -> dict:
    """Kết quả kể lại cho model, luôn theo trạng thái trong DB."""
    if a.status == "EXECUTED":
        return {"done": True, "result": a.result}
    if a.status == "FAILED":
        return {"error": a.result["error"], "message": a.result["message"]}
    if a.status in OUTCOMES:
        return {"done": False, "message": OUTCOMES[a.status]}
    return {"done": False, "message": UNKNOWN if a.status == "APPROVED" else "Đang chờ khách duyệt."}


def by_calls(conversation_id: str, call_ids: list[str]) -> dict[str, Action]:
    with db.factory() as session:
        rows = session.scalars(select(Action).where(Action.conversation_id == conversation_id, Action.tool_call_id.in_(call_ids)))
        return {a.tool_call_id: a for a in rows}


def waiting(message_id: str) -> bool:
    with db.factory() as session:
        return session.scalar(select(Action.id).where(Action.message_id == message_id, Action.status == "PENDING").limit(1)) is not None


def _sync_message(session: Session, a: Action) -> None:
    """Thẻ trong tin nhắn đã lưu theo trạng thái mới, để tải lại trang không thấy nút Duyệt nữa."""
    from agent_api.stream import MessageBuilder

    message = session.get(Message, a.message_id, with_for_update=True)
    if message is not None:
        builder = MessageBuilder(message.id, message.parts)
        for _ in builder.action_done(a.tool_call_id, card(a)):
            pass
        message.parts = builder.parts


def cancel_open(session: Session, conversation_id: str) -> None:
    """Khách nhắn tin mới thay vì bấm: đề xuất cũ không còn đúng ngữ cảnh nên hủy."""
    for a in session.scalars(select(Action).where(Action.conversation_id == conversation_id, Action.status == "PENDING").with_for_update()):
        _refuse(session, a, "CANCELLED", Actor(type="user", id=a.user_id))
        _sync_message(session, a)


def expire() -> int:
    """Job nền: hết 10 phút thì hủy, không bao giờ tự duyệt (US-2.3 AC3)."""
    with db.factory() as session, session.begin():
        rows = session.scalars(select(Action).where(Action.status == "PENDING", Action.expires_at <= _now())
                               .limit(500).with_for_update(skip_locked=True)).all()
        for a in rows:
            _refuse(session, a, "EXPIRED", Actor(type="system", id="agent"))
            _sync_message(session, a)
    return len(rows)
