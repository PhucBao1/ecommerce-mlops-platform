"""trả hàng theo từng món (lát 3, design doc returns 4.1)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.func.now()
    op.create_table(
        "returns",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("order_id", sa.String(40), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("seller_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("note", sa.Text, nullable=False),
        sa.Column("seller_note", sa.Text),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("condition", sa.String(12)),
        sa.Column("refund_cents", sa.BigInteger, nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.CheckConstraint("refund_cents >= 0", name="ck_returns_refund"),
    )
    op.create_index("ix_returns_order", "returns", ["order_id"])
    op.create_index("ix_returns_user", "returns", ["user_id", sa.text("created_at DESC")])
    op.create_index("ix_returns_seller", "returns", ["seller_id", sa.text("created_at DESC")])
    op.create_index("ix_returns_active", "returns", ["status", "deadline_at"],
                    postgresql_where=sa.text("status IN ('REQUESTED', 'APPROVED', 'SENT', 'REFUNDING')"))
    op.create_table(
        "return_items",
        sa.Column("return_id", sa.String(40), sa.ForeignKey("returns.id"), primary_key=True),
        sa.Column("variant_id", sa.String(40), primary_key=True),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("refund_cents", sa.BigInteger, nullable=False),
        sa.CheckConstraint("quantity > 0 AND refund_cents >= 0", name="ck_return_items"),
    )


def downgrade() -> None:
    op.drop_table("return_items")
    op.drop_table("returns")
