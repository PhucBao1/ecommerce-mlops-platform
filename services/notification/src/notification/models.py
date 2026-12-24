"""Bảng của notification_db (design doc notification 4.1)."""

from datetime import datetime

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

Timestamp = DateTime(timezone=True)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    type: Mapped[str]
    title: Mapped[str]
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str]
    order_id: Mapped[str | None]
    in_app: Mapped[bool]
    source_event_id: Mapped[str] = mapped_column(unique=True)
    read_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Preference(Base):
    """Chỉ lưu lựa chọn khác mặc định; không có dòng = bật."""

    __tablename__ = "preferences"

    user_id: Mapped[str] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(primary_key=True)
    enabled: Mapped[bool]


class EmailDelivery(Base):
    """Hàng đợi email. Địa chỉ người nhận hỏi identity lúc gửi, không lưu ở đây."""

    __tablename__ = "email_deliveries"

    notification_id: Mapped[str] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(default="PENDING")
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    last_error: Mapped[str | None]
