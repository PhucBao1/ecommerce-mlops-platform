"""Bảng của identity_db. Schema đổi qua Alembic (migrations/), không create_all lúc chạy."""

from datetime import datetime

from sqlalchemy import DateTime, String, func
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
