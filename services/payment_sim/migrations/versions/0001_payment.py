"""thanh toán, callback, sổ của cổng giả lập (lát 1)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_common.idempotency import create_idempotency_table
from ecom_events.migrations import create_outbox, create_processed_events
from sqlalchemy.dialects import postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("order_id", sa.String(40), nullable=False, unique=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("provider_amount", sa.BigInteger),
        sa.Column("provider_currency", sa.String(3)),
        sa.Column("fx_rate", sa.Numeric(18, 6)),
        sa.Column("status", sa.String(20), nullable=False, server_default="CREATED"),
        sa.Column("provider_ref", sa.String(64), unique=True),
        sa.Column("return_url", sa.Text),
        _now("created_at"),
        _now("updated_at"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.CheckConstraint("amount_cents > 0", name="ck_payments_amount"),
        sa.CheckConstraint("status IN ('CREATED','SUCCEEDED','FAILED','CANCELLED','REFUNDED')", name="ck_payments_status"),
    )
    op.create_table(
        "payment_callbacks",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("payment_id", sa.String(40)),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("raw", pg.JSONB, nullable=False),
        sa.Column("signature_ok", sa.Boolean, nullable=False),
        sa.Column("outcome", sa.String(30), nullable=False),
        _now("received_at"),
    )
    # Sổ riêng của "cổng": service chính chỉ biết kết quả qua IPN hoặc hỏi lại, như cổng thật
    op.create_table(
        "simulated_gateway",
        sa.Column("provider_ref", sa.String(64), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
        _now("updated_at"),
    )
    create_idempotency_table(op)
    create_outbox(op)
    create_processed_events(op)


def downgrade() -> None:
    for t in ("processed_events", "outbox", "idempotency_keys", "simulated_gateway", "payment_callbacks", "payments"):
        op.drop_table(t)
