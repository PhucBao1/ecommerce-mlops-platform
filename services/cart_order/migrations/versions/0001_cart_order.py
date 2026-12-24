"""giỏ, tồn kho, đơn hàng (lát 1)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_common.idempotency import create_idempotency_table
from ecom_events.migrations import create_outbox, create_processed_events
from sqlalchemy.dialects import postgresql as pg

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

STATUSES = "'PENDING','REJECTED','AWAITING_PAYMENT','CONFIRMED','SHIPPED','DELIVERED','CANCELLED'"


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "carts",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), unique=True),
        sa.Column("anonymous_id", sa.String(64), unique=True),
        _now("created_at"),
        _now("updated_at"),
        sa.CheckConstraint("(user_id IS NULL) <> (anonymous_id IS NULL)", name="ck_carts_one_owner"),
    )
    op.create_table(
        "cart_items",
        sa.Column("cart_id", sa.String(40), sa.ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("variant_id", sa.String(40), primary_key=True),
        sa.Column("quantity", sa.Integer, nullable=False),
        _now("added_at"),
        sa.CheckConstraint("quantity BETWEEN 1 AND 10", name="ck_cart_items_quantity"),
    )
    # Ràng buộc ở DB là chốt cuối: dù code sai, tồn kho không âm và không giữ quá số có (US-1.8)
    op.create_table(
        "stock",
        sa.Column("variant_id", sa.String(40), primary_key=True),
        sa.Column("on_hand", sa.Integer, nullable=False),
        sa.Column("reserved", sa.Integer, nullable=False, server_default="0"),
        sa.Column("version", sa.BigInteger, nullable=False, server_default="1"),
        sa.CheckConstraint("reserved >= 0 AND on_hand >= reserved", name="ck_stock_not_oversold"),
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("checkout_key", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("total_cents", sa.BigInteger, nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        sa.Column("items_snapshot", pg.JSONB, nullable=False),
        sa.Column("shipping", pg.JSONB, nullable=False),
        sa.Column("payment_method", sa.String(20), nullable=False),
        sa.Column("payment_id", sa.String(40)),
        sa.Column("payment_url", sa.Text),
        sa.Column("refund_status", sa.String(10), nullable=False, server_default="NONE"),
        sa.Column("cancel_reason", sa.String(40)),
        sa.Column("actor", pg.JSONB, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        _now("created_at"),
        _now("updated_at"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.UniqueConstraint("user_id", "checkout_key", name="uq_orders_checkout_key"),
        sa.CheckConstraint(f"status IN ({STATUSES})", name="ck_orders_status"),
        sa.CheckConstraint("refund_status IN ('NONE','PENDING','DONE')", name="ck_orders_refund"),
    )
    op.create_index("ix_orders_user", "orders", ["user_id", sa.text("created_at DESC"), sa.text("id DESC")])
    op.create_index("ix_orders_open", "orders", ["expires_at"],
                    postgresql_where=sa.text("status IN ('PENDING','AWAITING_PAYMENT')"))
    op.create_index("ix_orders_refund", "orders", ["id"], postgresql_where=sa.text("refund_status = 'PENDING'"))
    op.create_table(
        "reservations",
        sa.Column("order_id", sa.String(40), sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("variant_id", sa.String(40), sa.ForeignKey("stock.variant_id"), primary_key=True),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="HELD"),
        sa.CheckConstraint("status IN ('HELD','COMMITTED','RELEASED')", name="ck_reservations_status"),
    )
    op.create_table(
        "order_status_history",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.String(40), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(40)),
        sa.Column("actor", pg.JSONB, nullable=False),
        _now("at"),
    )
    op.create_index("ix_history_order", "order_status_history", ["order_id", "id"])
    create_idempotency_table(op)
    create_outbox(op)
    create_processed_events(op)


def downgrade() -> None:
    for t in ("processed_events", "outbox", "idempotency_keys", "order_status_history", "reservations",
              "orders", "stock", "cart_items", "carts"):
        op.drop_table(t)
