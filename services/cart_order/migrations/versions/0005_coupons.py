"""mã giảm giá của người bán (lát 3, design doc promotion-uplift 4.1)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.func.now()
    op.create_table(
        "coupons",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("seller_id", sa.String(64), nullable=False),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("value", sa.BigInteger, nullable=False),
        sa.Column("min_order_cents", sa.BigInteger, nullable=False),
        sa.Column("max_discount_cents", sa.BigInteger),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_redemptions", sa.Integer, nullable=False),
        sa.Column("redeemed_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("actor", sa.dialects.postgresql.JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.CheckConstraint("redeemed_count BETWEEN 0 AND max_redemptions", name="ck_coupons_redeemed"),
        # Khách luôn còn phải trả ít nhất 1 cent: cổng thanh toán không nhận đơn 0 đồng
        sa.CheckConstraint("(kind = 'percent' AND value BETWEEN 1 AND 90) OR (kind = 'amount' AND value > 0 AND value < min_order_cents)",
                           name="ck_coupons_value"),
    )
    op.create_index("ix_coupons_seller", "coupons", ["seller_id", sa.text("created_at DESC")])
    op.create_table(
        "coupon_redemptions",
        sa.Column("order_id", sa.String(40), sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("coupon_id", sa.String(40), sa.ForeignKey("coupons.id"), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("discount_cents", sa.BigInteger, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("released_at", sa.DateTime(timezone=True)),
    )
    # Mỗi khách dùng một mã một lần; đơn hủy thì dùng lại được
    op.create_index("uq_coupon_redemptions_active", "coupon_redemptions", ["coupon_id", "user_id"], unique=True,
                    postgresql_where=sa.text("released_at IS NULL"))
    op.add_column("orders", sa.Column("coupon_id", sa.String(40), sa.ForeignKey("coupons.id")))


def downgrade() -> None:
    op.drop_column("orders", "coupon_id")
    op.drop_table("coupon_redemptions")
    op.drop_table("coupons")
