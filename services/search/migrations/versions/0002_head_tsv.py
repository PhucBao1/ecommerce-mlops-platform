"""tsvector ngắn (tiêu đề, brand, danh mục) cho bước "khớp một phần"

Chấm ts_rank trên toàn văn cho hàng nghìn dòng mất ~70 ms ở 20.000 sản phẩm; trên cột ngắn ~5 ms.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

HEAD = """
setweight(to_tsvector('english', title), 'A') ||
setweight(to_tsvector('english', coalesce(brand, '') || ' ' || category_path), 'B')
"""


def upgrade() -> None:
    op.add_column("search_documents", sa.Column("head_tsv", pg.TSVECTOR, sa.Computed(HEAD, persisted=True)))
    op.create_index("ix_search_head_tsv", "search_documents", ["head_tsv"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_column("search_documents", "head_tsv")
