"""Bảng của recsys_db: bản sao sản phẩm/tồn kho và hành vi gần đây, dựng từ event."""

from datetime import datetime

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from sqlalchemy import DateTime, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column


class Item(Base):
    __tablename__ = "items"

    product_id: Mapped[str] = mapped_column(primary_key=True)
    variant_id: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    status: Mapped[str]
    version: Mapped[int]
    category_path: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    passage: Mapped[str | None]
    # float32; chỉ có ở sản phẩm không nằm trong mô hình, trống là đang chờ tính
    embedding: Mapped[bytes | None]
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Purchase(Base):
    """Đơn đã xác nhận, để đếm người mua. `cancelled` giữ cả khi event hủy tới trước event xác nhận."""

    __tablename__ = "purchases"

    order_id: Mapped[str] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    cancelled: Mapped[bool] = mapped_column(default=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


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
