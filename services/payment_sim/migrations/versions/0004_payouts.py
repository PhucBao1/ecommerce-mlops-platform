"""trả tiền cho người bán (lát 3, design doc ledger-and-payout 4.4)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payouts",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("seller_id", sa.String(64), nullable=False),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("requested_by", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount_cents > 0", name="ck_payouts_amount"),
        sa.CheckConstraint("status IN ('SUCCEEDED','FAILED')", name="ck_payouts_status"),
    )
    op.create_index("ix_payouts_seller", "payouts", ["seller_id", sa.text("created_at DESC")])


def downgrade() -> None:
    op.drop_table("payouts")
