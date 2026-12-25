"""người bán sửa sản phẩm: lịch sử giá, nhật ký thay đổi, khóa chống gửi lặp (lát 3, design doc seller-center 4.3)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op
from ecom_common.idempotency import create_idempotency_table
from sqlalchemy.dialects import postgresql as pg

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    create_idempotency_table(op)
    # Khóa lạc quan cho người sửa. Không dùng `version`: nó tăng cả khi có đánh giá mới
    op.add_column("products", sa.Column("revision", sa.Integer, nullable=False, server_default="1"))
    op.create_check_constraint("ck_products_status", "products", "status IN ('DRAFT','ACTIVE','HIDDEN')")
    op.create_index("ix_products_seller", "products", ["seller_id", sa.text("created_at DESC"), "id"])
    op.create_table(
        "price_history",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("variant_id", sa.String(40), sa.ForeignKey("variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("price_cents", sa.BigInteger, nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_price_history_variant", "price_history", ["variant_id", "changed_at"])
    op.execute("INSERT INTO price_history (variant_id, price_cents, changed_at) "
               "SELECT v.id, v.price_cents, p.created_at FROM variants v JOIN products p ON p.id = v.product_id")
    op.create_table(
        "seller_audit_log",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("seller_id", sa.String(40), nullable=False),
        sa.Column("product_id", sa.String(40), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("before", pg.JSONB, nullable=False),
        sa.Column("after", pg.JSONB, nullable=False),
        sa.Column("actor", pg.JSONB, nullable=False),
        # Dòng này hoàn tác dòng nào; UNIQUE nên một thay đổi chỉ hoàn tác được một lần
        sa.Column("undo_of", sa.BigInteger, sa.ForeignKey("seller_audit_log.id"), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_seller_audit_seller", "seller_audit_log", ["seller_id", sa.text("id DESC")])


def downgrade() -> None:
    op.drop_table("seller_audit_log")
    op.drop_table("price_history")
    op.drop_index("ix_products_seller", "products")
    op.drop_constraint("ck_products_status", "products")
    op.drop_column("products", "revision")
    op.drop_table("idempotency_keys")
