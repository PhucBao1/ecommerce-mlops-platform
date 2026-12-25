"""sổ cái bút toán kép, hoàn tiền từng phần (lát 3, design doc ledger-and-payout 4.1)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "ledger_accounts",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("owner_id", sa.String(64), nullable=False, server_default=""),
        sa.UniqueConstraint("kind", "owner_id", name="uq_ledger_accounts"),
        sa.CheckConstraint("kind IN ('gateway','held','seller','fee')", name="ck_ledger_accounts_kind"),
    )
    op.create_table(
        "ledger_transactions",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(100), nullable=False),
        _now("created_at"),
        sa.UniqueConstraint("kind", "reference", name="uq_ledger_transactions"),
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("transaction_id", sa.BigInteger, sa.ForeignKey("ledger_transactions.id"), nullable=False, index=True),
        sa.Column("account_id", sa.BigInteger, sa.ForeignKey("ledger_accounts.id"), nullable=False, index=True),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.CheckConstraint("amount_cents <> 0", name="ck_ledger_entries_amount"),
    )
    op.execute("""
        CREATE FUNCTION ledger_check_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF (SELECT sum(amount_cents) FROM ledger_entries WHERE transaction_id = NEW.transaction_id) <> 0 THEN
            RAISE EXCEPTION 'ledger transaction % is not balanced', NEW.transaction_id USING ERRCODE = 'check_violation';
          END IF;
          RETURN NULL;
        END $$""")
    # Kiểm lúc commit, khi mọi dòng của giao dịch đã có
    op.execute("""
        CREATE CONSTRAINT TRIGGER ledger_entries_balanced AFTER INSERT ON ledger_entries
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ledger_check_balanced()""")
    op.execute("""
        CREATE FUNCTION ledger_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
        END $$""")
    for table in ("ledger_accounts", "ledger_transactions", "ledger_entries"):
        op.execute(f"""
            CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION ledger_append_only()""")

    op.create_table(
        "refunds",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("payment_id", sa.String(40), sa.ForeignKey("payments.id"), nullable=False, index=True),
        sa.Column("return_id", sa.String(40), unique=True),
        sa.Column("seller_id", sa.String(64)),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="SUCCEEDED"),
        _now("created_at"),
        sa.CheckConstraint("amount_cents > 0", name="ck_refunds_amount"),
    )
    op.add_column("payments", sa.Column("refunded_cents", sa.BigInteger, nullable=False, server_default="0"))
    op.execute("UPDATE payments SET refunded_cents = amount_cents WHERE status = 'REFUNDED'")
    op.create_check_constraint("ck_payments_refunded", "payments", "refunded_cents BETWEEN 0 AND amount_cents")

    # Cổng tự giữ số tiền của nó, để đối soát với sổ cái từ hai nguồn độc lập
    op.add_column("simulated_gateway", sa.Column("amount_cents", sa.BigInteger, nullable=False, server_default="0"))
    op.add_column("simulated_gateway", sa.Column("refunded_cents", sa.BigInteger, nullable=False, server_default="0"))
    op.execute("""
        UPDATE simulated_gateway g SET amount_cents = p.amount_cents, refunded_cents = p.refunded_cents
        FROM payments p WHERE p.provider_ref = g.provider_ref""")
    op.execute("""
        INSERT INTO simulated_gateway (provider_ref, status, amount_cents, refunded_cents)
        SELECT provider_ref, status, amount_cents, refunded_cents FROM payments WHERE provider = 'cod'
        ON CONFLICT DO NOTHING""")


def downgrade() -> None:
    op.drop_column("simulated_gateway", "refunded_cents")
    op.drop_column("simulated_gateway", "amount_cents")
    op.drop_constraint("ck_payments_refunded", "payments")
    op.drop_column("payments", "refunded_cents")
    for t in ("refunds", "ledger_entries", "ledger_transactions", "ledger_accounts"):
        op.drop_table(t)
    op.execute("DROP FUNCTION ledger_append_only")
    op.execute("DROP FUNCTION ledger_check_balanced")
