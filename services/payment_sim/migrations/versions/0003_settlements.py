"""tiền theo từng đơn và người bán (lát 3, design doc ledger-and-payout 4.1)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_settlements",
        sa.Column("order_id", sa.String(40), primary_key=True),
        sa.Column("seller_id", sa.String(64), primary_key=True),
        sa.Column("gross_cents", sa.BigInteger, nullable=False),
        sa.Column("refunded_cents", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("fee_cents", sa.BigInteger, nullable=False, server_default="0"),
        # Mức phí lúc tạo: đổi cấu hình sau này không làm lệch khoản hoàn của đơn cũ
        sa.Column("fee_bps", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="HELD"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("released_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('HELD','RELEASED','CANCELLED')", name="ck_settlements_status"),
        sa.CheckConstraint("gross_cents >= 0 AND refunded_cents BETWEEN 0 AND gross_cents", name="ck_settlements_refunded"),
    )
    op.create_index("ix_settlements_seller", "order_settlements", ["seller_id", "created_at"])
    op.create_index("ix_settlements_due", "order_settlements", ["completed_at"], postgresql_where=sa.text("status = 'HELD'"))


def downgrade() -> None:
    op.drop_table("order_settlements")
