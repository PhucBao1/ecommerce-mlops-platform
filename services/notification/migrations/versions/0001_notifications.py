"""thông báo, tùy chọn, hàng đợi email (lát 2)

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_events.migrations import create_processed_events

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.func.now()
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("link", sa.String(300), nullable=False),
        sa.Column("order_id", sa.String(40)),
        sa.Column("in_app", sa.Boolean, nullable=False),
        sa.Column("source_event_id", sa.String(64), nullable=False, unique=True),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_notifications_user", "notifications", ["user_id", sa.text("created_at DESC"), sa.text("id DESC")],
                    postgresql_where=sa.text("in_app"))
    op.create_index("ix_notifications_unread", "notifications", ["user_id"],
                    postgresql_where=sa.text("in_app AND read_at IS NULL"))
    op.create_table(
        "preferences",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("type", sa.String(40), primary_key=True),
        sa.Column("channel", sa.String(10), primary_key=True),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.CheckConstraint("channel IN ('app','email')", name="ck_preferences_channel"),
    )
    op.create_table(
        "email_deliveries",
        sa.Column("notification_id", sa.String(40), sa.ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("last_error", sa.String(100)),
        sa.CheckConstraint("status IN ('PENDING','SENT','FAILED','SKIPPED')", name="ck_email_deliveries_status"),
    )
    op.create_index("ix_email_deliveries_due", "email_deliveries", ["next_attempt_at"],
                    postgresql_where=sa.text("status = 'PENDING'"))
    create_processed_events(op)


def downgrade() -> None:
    for table in ("processed_events", "email_deliveries", "preferences", "notifications"):
        op.drop_table(table)
