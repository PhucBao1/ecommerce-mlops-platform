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
    coupon_id: Mapped[str | None] = mapped_column(ForeignKey("coupons.id"))
    status: Mapped[str]
    total_cents: Mapped[int]  # khách trả, đã trừ mã giảm giá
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


class Coupon(Base):
    """Điều kiện không sửa được sau khi tạo; muốn dừng thì kéo `ends_at` về hiện tại."""

    __tablename__ = "coupons"

    id: Mapped[str] = mapped_column(primary_key=True)
    seller_id: Mapped[str]
    code: Mapped[str]
    kind: Mapped[str]
    value: Mapped[int]
    min_order_cents: Mapped[int]
    max_discount_cents: Mapped[int | None]
    starts_at: Mapped[datetime] = mapped_column(Timestamp)
    ends_at: Mapped[datetime] = mapped_column(Timestamp)
    max_redemptions: Mapped[int]
    redeemed_count: Mapped[int] = mapped_column(server_default="0")
    actor: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class CouponRedemption(Base):
    __tablename__ = "coupon_redemptions"

    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    coupon_id: Mapped[str] = mapped_column(ForeignKey("coupons.id"))
    user_id: Mapped[str]
    discount_cents: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    released_at: Mapped[datetime | None] = mapped_column(Timestamp)


class Return(Base):
    """Yêu cầu trả hàng của một người bán trong đơn. Máy trạng thái ở `returns.py`."""

    __tablename__ = "returns"

    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    seller_id: Mapped[str]
    user_id: Mapped[str]
    kind: Mapped[str]
    reason: Mapped[str]
    note: Mapped[str] = mapped_column(Text)  # khách tự viết, có thể có dữ liệu cá nhân: không vào event, log
    seller_note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str]
    condition: Mapped[str | None]
    refund_cents: Mapped[int]
    deadline_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
    version: Mapped[int] = mapped_column(default=1)

    order: Mapped[Order] = relationship()
    items: Mapped[list["ReturnItem"]] = relationship(order_by="ReturnItem.variant_id")


class ReturnItem(Base):
    __tablename__ = "return_items"

    return_id: Mapped[str] = mapped_column(ForeignKey("returns.id"), primary_key=True)
    variant_id: Mapped[str] = mapped_column(primary_key=True)
    quantity: Mapped[int]
    refund_cents: Mapped[int]
