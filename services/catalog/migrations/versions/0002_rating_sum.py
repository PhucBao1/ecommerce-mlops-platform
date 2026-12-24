"""tổng điểm sao, để cộng review mới không bị sai số làm tròn

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("rating_sum", sa.Numeric(14, 2), nullable=False, server_default="0"))
    op.execute("UPDATE products SET rating_sum = rating_avg * rating_count")


def downgrade() -> None:
    op.drop_column("products", "rating_sum")
