"""sản phẩm, gợi ý, job trích thuộc tính (lát 3)

Revision ID: 0001
Revises:
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op
from ecom_events.migrations import create_processed_events
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.func.now()
    op.create_table(
        "products",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("seller_id", sa.String(40)),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("branch", sa.String(40)),
        sa.Column("attributes", JSONB, nullable=False),
        sa.Column("missing", JSONB, nullable=False),
        sa.Column("missing_required", sa.Integer, nullable=False),
        sa.Column("seller_edited", sa.Boolean, nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("extracted_hash", sa.String(64)),
        sa.Column("queued_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_products_quality", "products", ["seller_id", sa.text("missing_required DESC"), "id"])
    op.create_index("ix_products_queued", "products", ["queued_at"], postgresql_where=sa.text("queued_at IS NOT NULL"))
    op.create_table(
        "suggestions",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("product_id", sa.String(40), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seller_id", sa.String(40)),
        sa.Column("branch", sa.String(40), nullable=False),
        sa.Column("attribute", sa.String(40), nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("evidence", sa.Text, nullable=False),
        sa.Column("confidence", sa.Float),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("final_value", sa.Text),
        sa.Column("decided_by", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending','accepted','edited','rejected','written','superseded')",
                           name="ck_suggestions_status"),
    )
    op.create_index("uq_suggestions_pending", "suggestions", ["product_id", "attribute"], unique=True,
                    postgresql_where=sa.text("status = 'pending'"))
    op.create_index("ix_suggestions_product", "suggestions", ["product_id"])
    op.create_table(
        "enrichment_jobs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("branch", sa.String(40)),
        sa.Column("max_products", sa.Integer),
        sa.Column("auto_write", sa.Boolean, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="QUEUED"),
        sa.Column("done", sa.Integer, nullable=False, server_default="0"),
        sa.Column("failed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("suggested", sa.Integer, nullable=False, server_default="0"),
        sa.Column("written", sa.Integer, nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Numeric(10, 6), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('QUEUED','RUNNING','DONE','STOPPED_BUDGET','FAILED')", name="ck_jobs_status"),
    )
    create_processed_events(op)


def downgrade() -> None:
    for table in ("processed_events", "enrichment_jobs", "suggestions", "products"):
        op.drop_table(table)
