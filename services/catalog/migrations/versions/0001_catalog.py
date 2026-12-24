"""danh mục, người bán, sản phẩm, biến thể, outbox (lát 1)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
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
        "categories",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("parent_id", sa.String(40), sa.ForeignKey("categories.id")),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("name_vi", sa.String(200)),
        sa.Column("slug", sa.String(200), nullable=False),
        # "cat_a/cat_b/cat_c": lọc cả nhánh con bằng LIKE tiền tố
        sa.Column("path", sa.String(200), nullable=False),
        sa.Column("level", sa.SmallInteger, nullable=False),
    )
    op.create_index("ix_categories_path", "categories", ["path"], postgresql_ops={"path": "varchar_pattern_ops"})
    op.create_table(
        "sellers",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("logo_url", sa.Text),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("source_id", sa.String(40), nullable=False, unique=True),
        sa.Column("seller_id", sa.String(40), sa.ForeignKey("sellers.id")),
        sa.Column("category_id", sa.String(40), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("brand", sa.String(300)),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("features", pg.ARRAY(sa.Text), nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("rating_avg", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.Column("rating_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("released_on", sa.Date),
        sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        _now("created_at"),
        _now("updated_at"),
    )
    op.create_index("ix_products_popular", "products", ["category_id", sa.text("rating_count DESC"), "id"])
    op.create_table(
        "variants",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("product_id", sa.String(40), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sku", sa.String(60), nullable=False, unique=True),
        sa.Column("price_cents", sa.BigInteger, nullable=False),
        sa.Column("list_price_cents", sa.BigInteger),
        sa.Column("attributes", pg.JSONB, nullable=False, server_default="{}"),
        sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.CheckConstraint("price_cents > 0", name="ck_variants_price_positive"),
    )
    op.create_index("ix_variants_product", "variants", ["product_id"])
    op.create_table(
        "product_attributes",
        sa.Column("product_id", sa.String(40), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.String(200), primary_key=True),
        sa.Column("source", sa.String(20), primary_key=True, server_default="dataset"),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("confidence", sa.Float),
        sa.Column("position", sa.SmallInteger, nullable=False, server_default="0"),
    )
    op.create_table(
        "product_images",
        sa.Column("product_id", sa.String(40), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("position", sa.SmallInteger, primary_key=True),
        sa.Column("url", sa.Text, nullable=False),
    )
    create_outbox(op)
    create_processed_events(op)


def downgrade() -> None:
    for table in ("processed_events", "outbox", "product_images", "product_attributes", "variants",
                  "products", "sellers", "categories"):
        op.drop_table(table)
