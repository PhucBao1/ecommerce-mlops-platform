"""đơn do agent đặt gắn mandate (lát 2)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("mandate_id", sa.String(40), unique=True))
    op.create_table(
        "mandate_holds",
        sa.Column("order_id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('PENDING','PLACED','RELEASING','RELEASED')", name="ck_mandate_holds_status"),
    )
    op.create_index("ix_mandate_holds_open", "mandate_holds", ["created_at"],
                    postgresql_where=sa.text("status IN ('PENDING','RELEASING')"))


def downgrade() -> None:
    op.drop_table("mandate_holds")
    op.drop_column("orders", "mandate_id")
