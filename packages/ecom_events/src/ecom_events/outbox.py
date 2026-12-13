"""Bảng `outbox` (EVENT_GUIDELINES mục 5) và `add_event`.

Service đưa `metadata` này vào migration của nó. `add_event` chỉ `session.add`,
nên dùng được với cả `Session` và `AsyncSession`:

    async with session.begin():
        session.add(order)
        add_event(session, envelope, key=order.id)
    # event chỉ tồn tại nếu transaction commit
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, LargeBinary, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ecom_events import registry
from ecom_events.envelope import Envelope


class Base(DeclarativeBase):
    pass


metadata = Base.metadata


class OutboxEvent(Base):
    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    topic: Mapped[str] = mapped_column(String(255))
    key: Mapped[str] = mapped_column(String(255))
    # Avro nhị phân chưa kèm schema id — relay gắn id lúc gửi, nên Registry
    # không truy cập được thì event vẫn nằm lại đây (US-0.7 AC3)
    payload_avro: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    __table_args__ = (
        # Relay quét `WHERE published_at IS NULL ORDER BY id` — chỉ mục từng phần theo id
        Index("ix_outbox_unpublished", "id", postgresql_where=published_at.is_(None)),
    )


def add_event(session, envelope: Envelope, key: str) -> OutboxEvent:
    """Ghi event vào outbox trong transaction đang mở; payload sai schema thì raise ngay."""
    row = OutboxEvent(topic=envelope.topic, key=str(key), payload_avro=registry.encode(envelope))
    session.add(row)
    return row
