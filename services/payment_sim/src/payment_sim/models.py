"""Bảng của payment_db (design doc payment-sim 4.2)."""

from datetime import datetime
from decimal import Decimal

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from sqlalchemy import DateTime, ForeignKey, Text, func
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
    # Tổng đã hoàn; hoàn hết thì status mới thành REFUNDED
    refunded_cents: Mapped[int] = mapped_column(default=0)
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
    amount_cents: Mapped[int] = mapped_column(default=0)
    refunded_cents: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Refund(Base):
    __tablename__ = "refunds"

    id: Mapped[str] = mapped_column(primary_key=True)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.id"))
    return_id: Mapped[str | None] = mapped_column(unique=True)
    seller_id: Mapped[str | None]
    amount_cents: Mapped[int]
    status: Mapped[str] = mapped_column(default="SUCCEEDED")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str]
    owner_id: Mapped[str] = mapped_column(default="")


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str]
    reference: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("ledger_transactions.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("ledger_accounts.id"))
    amount_cents: Mapped[int]


class OrderSettlement(Base):
    """Phần tiền của một người bán trong một đơn. `CANCELLED`: đơn hủy, không bao giờ nhả tiền."""

    __tablename__ = "order_settlements"

    order_id: Mapped[str] = mapped_column(primary_key=True)
    seller_id: Mapped[str] = mapped_column(primary_key=True)
    gross_cents: Mapped[int]
    refunded_cents: Mapped[int] = mapped_column(default=0)
    fee_cents: Mapped[int] = mapped_column(default=0)
    fee_bps: Mapped[int]
    status: Mapped[str] = mapped_column(default="HELD")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payout(Base):
    __tablename__ = "payouts"

    id: Mapped[str] = mapped_column(primary_key=True)
    seller_id: Mapped[str]
    amount_cents: Mapped[int]
    status: Mapped[str]
    requested_by: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
