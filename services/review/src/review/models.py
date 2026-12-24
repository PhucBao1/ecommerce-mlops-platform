"""Bảng của review_db (design doc review 4.1)."""

from datetime import datetime

from ecom_events.outbox import Base
from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

MAX_CONTENT = 5000


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[str] = mapped_column(primary_key=True)
    product_id: Mapped[str]
    # Người mua trên sàn: `sub` của Keycloak. Review Amazon: mã đã băm. Không bao giờ trả ra API
    user_id: Mapped[str]
    order_id: Mapped[str | None]
    rating: Mapped[int]
    title: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text)
    language: Mapped[str]
    is_verified_purchase: Mapped[bool]
    helpful_votes: Mapped[int] = mapped_column(default=0)
    source: Mapped[str]
    display_name: Mapped[str]
    sentiment_score: Mapped[float | None]
    sentiment_model: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="PUBLISHED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
