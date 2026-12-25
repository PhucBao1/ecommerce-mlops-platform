"""Bảng của order_db (design doc checkout-saga 4.1)."""

from datetime import datetime

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

OPEN = ("PENDING", "AWAITING_PAYMENT")
Timestamp = DateTime(timezone=True)


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str | None] = mapped_column(unique=True)
    anonymous_id: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class CartItem(Base):
    __tablename__ = "cart_items"

    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id"), primary_key=True)
    variant_id: Mapped[str] = mapped_column(primary_key=True)
    quantity: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Stock(Base):
    __tablename__ = "stock"

    variant_id: Mapped[str] = mapped_column(primary_key=True)
    on_hand: Mapped[int]
    reserved: Mapped[int] = mapped_column(server_default="0")
    version: Mapped[int] = mapped_column(server_default="1")


class Reservation(Base):
    __tablename__ = "reservations"

    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    variant_id: Mapped[str] = mapped_column(ForeignKey("stock.variant_id"), primary_key=True)
    quantity: Mapped[int]
    status: Mapped[str] = mapped_column(default="HELD")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    checkout_key: Mapped[str]
    mandate_id: Mapped[str | None]  # mandate đóng, chỉ đơn do agent đặt
    status: Mapped[str]
    total_cents: Mapped[int]
    currency: Mapped[str] = mapped_column(default="USD")
    items_snapshot: Mapped[list[dict]] = mapped_column(JSONB)
    # Địa chỉ giao hàng: dữ liệu cá nhân, chỉ ở cột này — không vào event, log
    shipping: Mapped[dict] = mapped_column(JSONB)
    payment_method: Mapped[str]
    payment_id: Mapped[str | None]
    payment_url: Mapped[str | None] = mapped_column(Text)
    refund_status: Mapped[str] = mapped_column(default="NONE")
    cancel_reason: Mapped[str | None]
    actor: Mapped[dict] = mapped_column(JSONB)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp)
    delivered_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    version: Mapped[int] = mapped_column(default=1)

    history: Mapped[list["OrderStatusHistory"]] = relationship(order_by="OrderStatusHistory.id")


class MandateHold(Base):
    """Ghi trước khi xin phép identity. Không có đơn đi kèm thì job trả lại hạn mức cho khách."""

    __tablename__ = "mandate_holds"

    order_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    status: Mapped[str] = mapped_column(default="PENDING")
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    status: Mapped[str]
    reason: Mapped[str | None]
    actor: Mapped[dict] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Shipment(Base):
    """Phần hàng của một shop trong đơn đã xác nhận. Đơn thành `SHIPPED` khi mọi shop đã gửi."""

    __tablename__ = "shipments"

    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    seller_id: Mapped[str] = mapped_column(primary_key=True)
    amount_cents: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    shipped_at: Mapped[datetime | None] = mapped_column(Timestamp)


class StockAdjustment(Base):
    __tablename__ = "stock_adjustments"

    id: Mapped[int] = mapped_column(primary_key=True)
    seller_id: Mapped[str]
    variant_id: Mapped[str] = mapped_column(ForeignKey("stock.variant_id"))
    quantity: Mapped[int]
    reason: Mapped[str]
    on_hand_after: Mapped[int]
    actor: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
