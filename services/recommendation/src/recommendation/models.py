"""Bảng của recsys_db: bản sao sản phẩm/tồn kho và hành vi gần đây, dựng từ event."""

from datetime import datetime

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column


class Item(Base):
    __tablename__ = "items"

    product_id: Mapped[str] = mapped_column(primary_key=True)
    variant_id: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    status: Mapped[str]
    version: Mapped[int]


class Stock(Base):
    __tablename__ = "stock"

    variant_id: Mapped[str] = mapped_column(primary_key=True)
    available: Mapped[int]
    version: Mapped[int]


class Activity(Base):
    """Một dòng cho mỗi (người, sản phẩm). `subject`: `u:<user_id>` hoặc `s:<session_id>` của khách."""

    __tablename__ = "activity"

    subject: Mapped[str] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(primary_key=True)
    purchased: Mapped[bool] = mapped_column(default=False)
    disliked: Mapped[bool] = mapped_column(default=False)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
