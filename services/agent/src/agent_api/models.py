"""Bảng của agent_db. Trạng thái đồ thị nằm ở các bảng `checkpoint*` do LangGraph tự quản."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Timestamp = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(primary_key=True)  # cũng là thread_id của LangGraph
    user_id: Mapped[str]
    persona: Mapped[str] = mapped_column(default="buyer")
    # Mỗi hội thoại chỉ chạy một lượt một lúc; quá hạn coi như lượt trước đã chết
    busy_until: Mapped[datetime | None] = mapped_column(Timestamp)
    retain_until: Mapped[datetime] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Message(Base):
    """Bản để hiển thị lại, theo `UIMessage.parts` của AI SDK. Model đọc lịch sử từ checkpoint."""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str]
    parts: Mapped[list[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.clock_timestamp())


class Action(Base):
    """Một việc ghi của agent. Trạng thái duyệt chỉ nằm ở đây, không bao giờ lấy từ tin nhắn client gửi (A12).

    PENDING → APPROVED → EXECUTED | FAILED;  PENDING → REJECTED | EXPIRED | CANCELLED (khách nhắn tin mới)
    """

    __tablename__ = "pending_actions"

    id: Mapped[str] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    message_id: Mapped[str]  # tin nhắn trả lời đang dở, cũng là "lượt"
    tool_call_id: Mapped[str]
    user_id: Mapped[str]
    tool: Mapped[str]
    args: Mapped[dict] = mapped_column(JSONB)
    args_hash: Mapped[str]
    target: Mapped[str]  # thứ bị tác động; bị từ chối rồi thì không đề xuất lại trong cùng lượt
    preview: Mapped[dict] = mapped_column(JSONB)  # nội dung thẻ duyệt
    mode: Mapped[int]
    mandate_id: Mapped[str | None]
    status: Mapped[str]
    result: Mapped[dict | None] = mapped_column(JSONB)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.clock_timestamp())
