"""vector cho hàng mới, đơn đã mua để tính hàng thịnh hành

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("items", sa.Column("category_path", ARRAY(sa.Text)))
    op.add_column("items", sa.Column("passage", sa.Text))
    op.add_column("items", sa.Column("embedding", sa.LargeBinary))
    op.add_column("items", sa.Column("embedded_at", sa.DateTime(timezone=True)))
    op.create_table(
        "purchases",
        sa.Column("order_id", sa.String(40), primary_key=True),
        sa.Column("product_id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("cancelled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_purchases_age", "purchases", ["purchased_at"])


def downgrade() -> None:
    op.drop_table("purchases")
    for column in ("embedded_at", "embedding", "passage", "category_path"):
        op.drop_column("items", column)
