"""sản phẩm, tồn kho, hành vi gần đây (lát 1)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_events.migrations import create_processed_events

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "items",
        sa.Column("product_id", sa.String(40), primary_key=True),
        sa.Column("variant_id", sa.String(40), nullable=False, unique=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
    )
    op.create_table(
        "stock",
        sa.Column("variant_id", sa.String(40), primary_key=True),
        sa.Column("available", sa.Integer, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
    )
    op.create_table(
        "activity",
        sa.Column("subject", sa.String(70), primary_key=True),
        sa.Column("product_id", sa.String(40), primary_key=True),
        sa.Column("purchased", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("disliked", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("last_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_activity_recent", "activity", ["subject", sa.text("last_at DESC")])
    op.create_index("ix_activity_age", "activity", ["last_at"])
    create_processed_events(op)


def downgrade() -> None:
    for table in ("processed_events", "activity", "stock", "items"):
        op.drop_table(table)
