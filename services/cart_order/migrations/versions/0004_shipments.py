"""giao hàng theo từng shop, nhật ký chỉnh tồn (lát 3, design doc seller-center 4.1)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shipments",
        sa.Column("order_id", sa.String(40), sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("seller_id", sa.String(64), primary_key=True),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("shipped_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_shipments_seller", "shipments", ["seller_id", sa.text("created_at DESC"), "order_id"])
    op.create_index("ix_shipments_waiting", "shipments", ["created_at"], postgresql_where=sa.text("shipped_at IS NULL"))
    # Đơn đã xác nhận trước bản này. Đơn hủy trước khi xác nhận thì người bán không cần thấy
    op.execute("""
        INSERT INTO shipments (order_id, seller_id, amount_cents, created_at, shipped_at)
        SELECT o.id, coalesce(i->>'seller_id', 'house'), sum((i->>'unit_price_cents')::bigint * (i->>'quantity')::int),
               c.at, max(s.at)
        FROM orders o CROSS JOIN LATERAL jsonb_array_elements(o.items_snapshot) i
        JOIN (SELECT order_id, min(at) AS at FROM order_status_history WHERE status = 'CONFIRMED' GROUP BY order_id) c
             ON c.order_id = o.id
        LEFT JOIN (SELECT order_id, min(at) AS at FROM order_status_history WHERE status = 'SHIPPED' GROUP BY order_id) s
             ON s.order_id = o.id
        GROUP BY o.id, coalesce(i->>'seller_id', 'house'), c.at""")
    op.create_table(
        "stock_adjustments",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("seller_id", sa.String(64), nullable=False),
        sa.Column("variant_id", sa.String(40), sa.ForeignKey("stock.variant_id"), nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("on_hand_after", sa.Integer, nullable=False),
        sa.Column("actor", pg.JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_stock_adjustments_seller", "stock_adjustments", ["seller_id", sa.text("id DESC")])


def downgrade() -> None:
    op.drop_table("stock_adjustments")
    op.drop_table("shipments")
