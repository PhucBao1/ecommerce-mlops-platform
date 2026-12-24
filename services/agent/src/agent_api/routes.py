"""API hội thoại (agent-v2 4.6). Danh tính chỉ từ JWT; hội thoại của người khác trả 404 (US-2.9)."""

from datetime import datetime
from typing import Annotated, Literal

from ecom_common.auth import Principal, require_user_actor
from ecom_common.problems import ProblemError, not_found
from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from agent_api import actions, cost_guard, turn
from agent_api.clients import Backends, CustomerApi, get_backends
from agent_api.db import db, get_checkpointer
from agent_api.graph import build
from agent_api.guardrails import check_rate, redact_pii
from agent_api.llm import get_llm
from agent_api.models import Conversation, Message
from agent_api.policies import PolicyIndex, get_policies
from agent_api.settings import get_settings
from agent_api.stream import HEADERS, MessageBuilder
from agent_api.tools import ToolContext

router = APIRouter(prefix="/v1", tags=["conversations"])


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: Literal["buyer"] = "buyer"


class ConversationOut(BaseModel):
    id: str
    created_at: datetime


class UiMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    parts: list[dict]


class ConversationDetail(ConversationOut):
    messages: list[UiMessage]


class MessageIn(BaseModel):
    """Chỉ câu mới. Client không gửi lại lịch sử, nên không dựng được lời trợ lý hay lần duyệt giả (A12)."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: Annotated[str, StringConstraints(max_length=40)]
    helpful: bool


def user_token(credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer())) -> str:
    return credentials.credentials


def _own(session: Session, conversation_id: str, principal: Principal) -> Conversation:
    row = session.get(Conversation, conversation_id)
    if row is None or row.user_id != principal.user_id:
        raise not_found("hội thoại")
    return row


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(body: ConversationCreate, principal: Principal = Depends(require_user_actor),
                        session: Session = Depends(db.session)):
    row = Conversation(id=turn.new_id("cnv"), user_id=principal.user_id, persona=body.persona,
                       retain_until=turn.now() + turn.KEEP_WITHOUT)
    session.add(row)
    session.flush()
    session.refresh(row)
    session.commit()
    return ConversationOut(id=row.id, created_at=row.created_at)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    row = _own(session, conversation_id, principal)
    messages = session.scalars(select(Message).where(Message.conversation_id == row.id).order_by(Message.created_at)).all()
    return ConversationDetail(id=row.id, created_at=row.created_at,
                              messages=[UiMessage(id=m.id, role=m.role, parts=m.parts) for m in messages])


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, principal: Principal = Depends(require_user_actor),
                        session: Session = Depends(db.session), checkpointer=Depends(get_checkpointer)):
    row = _own(session, conversation_id, principal)
    turn.claim(session, row.id)  # lượt đang chạy sẽ ghi lại checkpoint sau khi ta xóa
    checkpointer.delete_thread(row.id)
    session.delete(row)
    session.commit()
    return Response(status_code=204)


def runner(token: str = Depends(user_token), backends: Backends = Depends(get_backends), policies: PolicyIndex = Depends(get_policies),
           llm=Depends(get_llm), checkpointer=Depends(get_checkpointer), principal: Principal = Depends(require_user_actor)):
    def make(conversation_id: str, out: MessageBuilder) -> turn.Turn:
        return turn.Turn(build(checkpointer), llm, ToolContext(CustomerApi(token, backends), policies), principal.user_id,
                         conversation_id, out)

    return make


STREAM = {"response_class": StreamingResponse,
          "responses": {200: {"content": {"text/event-stream": {}}, "description": "AI SDK UI message stream v1"}}}


def _stream(session: Session, chunks) -> StreamingResponse:
    # Giành chỗ chạy trước khi commit: hết chỗ thì tin nhắn, cờ bận và lần duyệt đều không được lưu
    return StreamingResponse(turn.in_background(session, chunks), media_type="text/event-stream", headers=HEADERS)


@router.post("/conversations/{conversation_id}/messages", **STREAM)
def send_message(conversation_id: str, body: MessageIn, principal: Principal = Depends(require_user_actor),
                 session: Session = Depends(db.session), new_turn=Depends(runner)):
    _own(session, conversation_id, principal)
    check_rate(principal.user_id)
    cost_guard.check_budget(principal.user_id)
    text = redact_pii(body.text)
    turn.claim(session, conversation_id)
    actions.cancel_open(session, conversation_id)
    session.add(Message(id=turn.new_id("msg"), conversation_id=conversation_id, role="user", parts=[{"type": "text", "text": text}]))
    t = new_turn(conversation_id, MessageBuilder(turn.new_id("msg")))
    return _stream(session, lambda connected: t.ask(text, connected))


def _decide(action_id: str, approved: bool, principal: Principal, session: Session, new_turn) -> StreamingResponse:
    conversation_id = actions.owned(session, action_id, principal.user_id).conversation_id
    if approved and not get_settings().agent_write_tools_enabled:
        raise ProblemError(503, "WRITE_TOOLS_DISABLED", "Trợ lý đang tạm ngừng làm thay, bạn tự làm trên trang giúp mình nhé")
    turn.claim(session, conversation_id)
    action = actions.decide(session, action_id, approved)
    message = session.get(Message, action.message_id)
    if message is None:
        raise ProblemError(409, "ACTION_NOT_READY", "Trợ lý chưa trả lời xong, chờ một chút nhé")
    t = new_turn(conversation_id, MessageBuilder(message.id, message.parts))
    return _stream(session, lambda connected: t.resume(action_id, connected))


@router.post("/agent-actions/{action_id}:approve", tags=["actions"], **STREAM)
def approve_action(action_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session),
                   new_turn=Depends(runner)):
    """Chỉ phiên của khách; token agent bị từ chối (A3). Trả stream làm tiếp câu trả lời đang dở.

    `propose_cart`: client phải duyệt mandate ở identity trước, agent chỉ hỏi lại trạng thái.
    """
    return _decide(action_id, True, principal, session, new_turn)


@router.post("/agent-actions/{action_id}:reject", tags=["actions"], **STREAM)
def reject_action(action_id: str, principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session),
                  new_turn=Depends(runner)):
    return _decide(action_id, False, principal, session, new_turn)


@router.post("/feedback", status_code=204, tags=["feedback"])
def give_feedback(body: FeedbackIn, principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    message = session.get(Message, body.message_id)
    if message is None or message.role != "assistant":
        raise not_found("tin nhắn")
    _own(session, message.conversation_id, principal)
    payload = {"conversation_id": message.conversation_id, "message_id": message.id, "helpful": body.helpful}
    add_event(session, build_envelope("agent.feedback.given.v1", payload, producer="agent", user_id=principal.user_id,
                                      actor=Actor(type="user", id=principal.user_id)), key=message.id)
    session.commit()
    return Response(status_code=204)
