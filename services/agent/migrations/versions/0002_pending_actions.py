"""hành động của agent và outbox (lát 2)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from ecom_events.migrations import create_outbox
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pending_actions",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("conversation_id", sa.String(40), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.String(40), nullable=False),
        sa.Column("tool_call_id", sa.String(100), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("tool", sa.String(40), nullable=False),
        sa.Column("args", JSONB, nullable=False),
        sa.Column("args_hash", sa.String(64), nullable=False),
        sa.Column("target", sa.String(60), nullable=False),
        sa.Column("preview", JSONB, nullable=False),
        sa.Column("mode", sa.Integer, nullable=False),
        sa.Column("mandate_id", sa.String(40)),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("result", JSONB),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.clock_timestamp()),
        sa.UniqueConstraint("message_id", "tool_call_id"),
        sa.CheckConstraint("status IN ('PENDING','APPROVED','EXECUTED','FAILED','REJECTED','EXPIRED','CANCELLED')",
                           name="pending_actions_status"),
    )
    op.create_index("pending_actions_open", "pending_actions", ["expires_at"], postgresql_where=sa.text("status = 'PENDING'"))
    op.create_index("pending_actions_conversation", "pending_actions", ["conversation_id"])
    create_outbox(op)


def downgrade() -> None:
    op.drop_table("outbox")
    op.drop_table("pending_actions")
