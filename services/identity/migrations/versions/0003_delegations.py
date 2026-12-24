"""ủy quyền, mandate, sổ địa chỉ, đồng ý theo mục đích

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

NOW = sa.func.now()


def _at(name: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **kwargs)


def upgrade() -> None:
    op.create_table(
        "delegations",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("agent_client", sa.String(40), nullable=False),
        sa.Column("mode", sa.SmallInteger, nullable=False),
        sa.Column("max_order_cents", sa.Integer),
        sa.Column("max_total_cents", sa.Integer),
        sa.Column("spent_cents", sa.Integer, nullable=False, server_default="0"),
        _at("expires_at", nullable=False),
        _at("revoked_at"),
        _at("created_at", nullable=False, server_default=NOW),
        sa.CheckConstraint("mode BETWEEN 1 AND 4", name="delegation_mode"),
        sa.CheckConstraint("spent_cents >= 0", name="delegation_spent"),
        sa.CheckConstraint("mode < 4 OR (max_order_cents > 0 AND max_total_cents > 0)", name="delegation_limits"),
    )
    # Mỗi người chỉ có một ủy quyền còn hiệu lực cho mỗi agent
    op.create_index("delegations_active", "delegations", ["user_id", "agent_client"], unique=True,
                    postgresql_where=sa.text("revoked_at IS NULL"))
    op.create_table(
        "mandates",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("delegation_id", sa.String(40), sa.ForeignKey("delegations.id")),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("parent_id", sa.String(40), sa.ForeignKey("mandates.id")),
        sa.Column("constraints", JSONB),
        sa.Column("cart_snapshot", JSONB),
        sa.Column("cart_hash", sa.String(64)),
        sa.Column("total_cents", sa.Integer),
        sa.Column("order_id", sa.String(40), unique=True),
        sa.Column("used_orders", sa.Integer, nullable=False, server_default="0"),
        sa.Column("used_cents", sa.Integer, nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False),
        _at("approved_at"),
        _at("expires_at", nullable=False),
        sa.Column("server_mac", sa.String(64), nullable=False),
        _at("created_at", nullable=False, server_default=NOW),
        sa.CheckConstraint("kind IN ('open', 'closed')", name="mandate_kind"),
        sa.CheckConstraint("used_orders >= 0 AND used_cents >= 0", name="mandate_used"),
    )
    op.create_index("mandates_user", "mandates", ["user_id", "created_at"])
    op.create_index("mandates_delegation", "mandates", ["delegation_id"])
    op.create_table(
        "mandate_events",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("mandate_id", sa.String(40), sa.ForeignKey("mandates.id"), nullable=False, index=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(60)),
        sa.Column("actor", sa.String(80), nullable=False),
        _at("at", nullable=False, server_default=NOW),
    )
    op.create_table(
        "addresses",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False, index=True),
        sa.Column("label", sa.String(30), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("line", sa.String(200), nullable=False),
        sa.Column("province", sa.String(100), nullable=False),
        sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false()),
        _at("created_at", nullable=False, server_default=NOW),
    )
    op.create_index("addresses_default", "addresses", ["user_id"], unique=True, postgresql_where=sa.text("is_default"))
    op.create_table(
        "consents",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("purpose", sa.String(30), primary_key=True),
        sa.Column("granted", sa.Boolean, nullable=False),
        _at("updated_at", nullable=False, server_default=NOW),
    )


def downgrade() -> None:
    for table in ("consents", "addresses", "mandate_events", "mandates", "delegations"):
        op.drop_table(table)
