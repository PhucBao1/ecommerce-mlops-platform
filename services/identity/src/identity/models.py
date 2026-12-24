"""Bảng của identity_db. Schema đổi qua Alembic (migrations/), không create_all lúc chạy."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    """Phần hồ sơ do identity giữ. Email, họ tên, mật khẩu nằm ở Keycloak (đọc từ token).

    `user_id` = `sub` của Keycloak — bảng ánh xạ định danh giả ↔ dữ liệu cá nhân chỉ ở
    identity_db (DATA_PRIVACY mục 4). `phone` là dữ liệu cá nhân: không log, không event.
    """

    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    locale: Mapped[str] = mapped_column(String(10), nullable=False, server_default="vi")
    # Đồng ý theo mục đích `personalization` (DATA_PRIVACY mục 2); tắt thì gợi ý trả hàng thịnh hành
    personalization: Mapped[bool] = mapped_column(nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


Timestamp = DateTime(timezone=True)


class Delegation(Base):
    """Mức tự chủ khách cho một agent. Không có dòng còn hiệu lực = chế độ 1 (chỉ tư vấn)."""

    __tablename__ = "delegations"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    agent_client: Mapped[str]
    mode: Mapped[int]
    max_order_cents: Mapped[int | None]
    max_total_cents: Mapped[int | None]
    spent_cents: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Mandate(Base):
    """Bằng chứng khách đã đồng ý điều gì. `open`: ràng buộc; `closed`: một giỏ hoặc một đơn cụ thể."""

    __tablename__ = "mandates"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    delegation_id: Mapped[str | None] = mapped_column(ForeignKey("delegations.id"))
    kind: Mapped[str]
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("mandates.id"))
    constraints: Mapped[dict | None] = mapped_column(JSONB)
    cart_snapshot: Mapped[list[dict] | None] = mapped_column(JSONB)
    cart_hash: Mapped[str | None]
    total_cents: Mapped[int | None]
    order_id: Mapped[str | None] = mapped_column(unique=True)
    used_orders: Mapped[int] = mapped_column(default=0)
    used_cents: Mapped[int] = mapped_column(default=0)
    status: Mapped[str]
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    server_mac: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class MandateEvent(Base):
    """Nhật ký kiểm toán: chỉ thêm, không sửa, không xóa."""

    __tablename__ = "mandate_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    mandate_id: Mapped[str] = mapped_column(ForeignKey("mandates.id"))
    status: Mapped[str]
    reason: Mapped[str | None]
    actor: Mapped[str]
    at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Address(Base):
    """Dữ liệu cá nhân: không log, không event, không đưa cho agent."""

    __tablename__ = "addresses"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    label: Mapped[str]
    full_name: Mapped[str]
    phone: Mapped[str]
    line: Mapped[str]
    province: Mapped[str]
    is_default: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())


class Consent(Base):
    __tablename__ = "consents"

    user_id: Mapped[str] = mapped_column(primary_key=True)
    purpose: Mapped[str] = mapped_column(primary_key=True)
    granted: Mapped[bool]
    updated_at: Mapped[datetime] = mapped_column(Timestamp, server_default=func.now())
