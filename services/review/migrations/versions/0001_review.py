"""đánh giá sản phẩm (lát 1)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_events.migrations import create_outbox

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("product_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("order_id", sa.String(64)),
        sa.Column("rating", sa.SmallInteger, nullable=False),
        sa.Column("title", sa.Text, nullable=False, server_default=""),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("is_verified_purchase", sa.Boolean, nullable=False),
        sa.Column("helpful_votes", sa.Integer, nullable=False, server_default="0"),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("display_name", sa.String(60), nullable=False),
        sa.Column("sentiment_score", sa.Float),
        sa.Column("sentiment_model", sa.String(100)),
        sa.Column("status", sa.String(12), nullable=False, server_default="PUBLISHED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "product_id", "order_id", name="uq_reviews_once_per_order"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating"),
        sa.CheckConstraint("language IN ('en','vi')", name="ck_reviews_language"),
        sa.CheckConstraint("status IN ('PUBLISHED','PENDING','HIDDEN')", name="ck_reviews_status"),
        sa.CheckConstraint("(source = 'native' AND order_id IS NOT NULL) OR source = 'amazon_import'",
                           name="ck_reviews_source"),
    )
    op.create_index("ix_reviews_helpful", "reviews",
                    ["product_id", sa.text("helpful_votes DESC"), sa.text("created_at DESC"), sa.text("id DESC")])
    op.create_index("ix_reviews_newest", "reviews", ["product_id", sa.text("created_at DESC"), sa.text("id DESC")])
    op.create_index("ix_reviews_native_user", "reviews", ["user_id", "created_at"],
                    postgresql_where=sa.text("source = 'native'"))
    create_outbox(op)


def downgrade() -> None:
    op.drop_table("outbox")
    op.drop_table("reviews")
