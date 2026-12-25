"""hoàn thành đơn (lát 3, design doc ledger-and-payout 4.3)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


STATUSES = "'PENDING','REJECTED','AWAITING_PAYMENT','CONFIRMED','SHIPPED','DELIVERED','CANCELLED'"


def upgrade() -> None:
    op.drop_constraint("ck_orders_status", "orders")
    op.create_check_constraint("ck_orders_status", "orders", f"status IN ({STATUSES},'COMPLETED')")
    # Mốc tính hạn hoàn thành và hạn trả hàng; updated_at đổi theo mọi việc khác của đơn
    op.add_column("orders", sa.Column("delivered_at", sa.DateTime(timezone=True)))
    op.execute("""
        UPDATE orders o SET delivered_at = h.at
        FROM (SELECT order_id, min(at) AS at FROM order_status_history WHERE status = 'DELIVERED' GROUP BY order_id) h
        WHERE h.order_id = o.id""")
    op.create_index("ix_orders_delivered", "orders", ["delivered_at"], postgresql_where=sa.text("status = 'DELIVERED'"))


def downgrade() -> None:
    op.drop_index("ix_orders_delivered", "orders")
    op.drop_column("orders", "delivered_at")
    op.drop_constraint("ck_orders_status", "orders")
    op.create_check_constraint("ck_orders_status", "orders", f"status IN ({STATUSES})")
