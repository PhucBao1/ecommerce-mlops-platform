"""chỉ mục tìm kiếm: tsvector + pgvector (lát 1)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_events.migrations import create_processed_events
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TSV = """
setweight(to_tsvector('english', title), 'A') ||
setweight(to_tsvector('english', coalesce(brand, '') || ' ' || category_path), 'B') ||
setweight(to_tsvector('english', attrs_text), 'C')
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "search_documents",
        sa.Column("product_id", sa.String(40), primary_key=True),
        sa.Column("variant_id", sa.String(40), nullable=False, unique=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("brand", sa.String(300)),
        sa.Column("category_ids", pg.ARRAY(sa.Text), nullable=False),
        sa.Column("category_path", sa.Text, nullable=False),
        sa.Column("attrs_text", sa.Text, nullable=False, server_default=""),
        sa.Column("price_cents", sa.BigInteger, nullable=False),
        sa.Column("thumbnail_url", sa.Text),
        sa.Column("rating_avg", sa.Float, nullable=False, server_default="0"),
        sa.Column("rating_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("in_stock", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("tsv", pg.TSVECTOR, sa.Computed(TSV, persisted=True)),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=False),
    )
    op.create_index("ix_search_tsv", "search_documents", ["tsv"], postgresql_using="gin")
    op.create_index("ix_search_embedding", "search_documents", ["embedding"], postgresql_using="hnsw",
                    postgresql_ops={"embedding": "vector_cosine_ops"})
    op.create_index("ix_search_title_trgm", "search_documents", ["title"], postgresql_using="gin",
                    postgresql_ops={"title": "gin_trgm_ops"})
    op.create_index("ix_search_categories", "search_documents", ["category_ids"], postgresql_using="gin")
    # Tồn kho tới từ topic khác, có thể trước cả sản phẩm → giữ riêng rồi chép vào in_stock
    op.create_table(
        "variant_stock",
        sa.Column("variant_id", sa.String(40), primary_key=True),
        sa.Column("available", sa.Integer, nullable=False),
        sa.Column("version", sa.BigInteger, nullable=False),
    )
    create_processed_events(op)


def downgrade() -> None:
    for table in ("processed_events", "variant_stock", "search_documents"):
        op.drop_table(table)
