"""Bảng của payment_db (design doc payment-sim 4.2)."""

from datetime import datetime
from decimal import Decimal

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from sqlalchemy import Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

FINAL = frozenset({"SUCCEEDED", "FAILED", "CANCELLED", "REFUNDED"})


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[str]
    provider: Mapped[str]
    amount_cents: Mapped[int]
    currency: Mapped[str] = mapped_column(default="USD")
    provider_amount: Mapped[int | None]
    provider_currency: Mapped[str | None]
    fx_rate: Mapped[Decimal | None]
    status: Mapped[str] = mapped_column(default="CREATED")
    provider_ref: Mapped[str | None] = mapped_column(unique=True)
    return_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    version: Mapped[int] = mapped_column(default=1)


class PaymentCallback(Base):
    __tablename__ = "payment_callbacks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    payment_id: Mapped[str | None]
    provider: Mapped[str]
    raw: Mapped[dict] = mapped_column(JSONB)
    signature_ok: Mapped[bool]
    outcome: Mapped[str]
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())


class GatewayRecord(Base):
    __tablename__ = "simulated_gateway"

    provider_ref: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
