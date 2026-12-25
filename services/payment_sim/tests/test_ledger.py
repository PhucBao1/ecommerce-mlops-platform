"""Sổ cái (US-3.12; design doc ledger-and-payout 4.1–4.2, 4.6–4.7)."""

import random
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from payment_sim import ledger
from payment_sim.backfill_ledger import backfill
from payment_sim.models import GatewayRecord, LedgerEntry, LedgerTransaction, Payment, Refund
from payment_sim.reconcile import reconcile
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

CLEAN = {"unbalanced": [], "gateway_vs_payments": [], "charge_vs_payments": [], "order_vs_payments": [], "gateway_vs_payouts": [], "gateway_balance": []}


@pytest.fixture
def paid(client, create):
    def _paid(order="ord_00000001", amount=10000):
        payment = create(order, amount).json()
        client.post(f"/pay/{payment['id']}", data={"result": "success"})
        return payment

    return _paid


@pytest.fixture
def refund(client, service):
    def _refund(payment, key=None, **body):
        return client.post(f"/v1/payments/{payment['id']}:refund", json=body,
                           headers={**service, "Idempotency-Key": key or str(uuid.uuid4())})

    return _refund


def balances(database, order="ord_00000001"):
    with database.factory() as s:
        return ledger.balance(s, "gateway"), ledger.balance(s, "held", order)


def test_us_3_12_payment_and_refund_are_balanced_entries(paid, refund, database):
    p = paid()
    assert balances(database) == (10000, -10000)
    assert refund(p).json()["status"] == "REFUNDED"
    assert balances(database) == (0, 0)
    with database.factory() as s:
        assert s.scalar(select(func.sum(LedgerEntry.amount_cents))) == 0
        assert [t.kind for t in s.scalars(select(LedgerTransaction).order_by(LedgerTransaction.id))] == ["charge", "refund"]


def test_us_3_12_cod_is_charged_when_collected(create, database):
    create(provider="cod", amount=700)
    assert balances(database) == (700, -700)
    assert reconcile() == CLEAN


def test_us_3_12_ac1_same_thing_is_recorded_once(client, create, database, chaos):
    chaos(SIM_DUPLICATE_IPN_RATE=1)
    p = create().json()
    client.post(f"/pay/{p['id']}", data={"result": "success"})
    with database.factory() as s, s.begin():
        assert ledger.record_charge(s, s.get(Payment, p["id"])) is False
    assert balances(database) == (5000, -5000)


def test_us_3_12_ac2_database_refuses_changes(paid, database):
    paid()
    for sql in ("UPDATE ledger_entries SET amount_cents = 1", "DELETE FROM ledger_entries",
                "UPDATE ledger_transactions SET reference = 'x'", "DELETE FROM ledger_transactions",
                "UPDATE ledger_accounts SET owner_id = 'x'"):
        with pytest.raises(DBAPIError, match="append-only"), database.factory() as s, s.begin():
            s.execute(text(sql))


def test_us_3_12_database_refuses_an_unbalanced_transaction(database, client):
    with pytest.raises(DBAPIError, match="not balanced"), database.factory() as s, s.begin():
        row = LedgerTransaction(kind="charge", reference="x")
        s.add(row)
        s.flush()
        s.add(LedgerEntry(transaction_id=row.id, account_id=ledger.account_id(s, "gateway"), amount_cents=5))
    with pytest.raises(ValueError), database.factory() as s:
        ledger.post(s, "charge", "y", [("gateway", "", 5), ("held", "o", -4)])


def test_partial_refunds_never_exceed_what_was_paid(paid, refund, database):
    p = paid()
    first = refund(p, amount_cents=4000, return_id="ret_1").json()
    assert (first["status"], first["refunded_cents"]) == ("SUCCEEDED", 4000)
    # Cùng yêu cầu trả, khóa khác: không hoàn thêm. Cùng yêu cầu, số khác: từ chối
    assert refund(p, amount_cents=4000, return_id="ret_1").json()["refunded_cents"] == 4000
    assert refund(p, amount_cents=4001, return_id="ret_1").json()["code"] == "NOT_REFUNDABLE"
    assert refund(p, amount_cents=6001).json()["code"] == "NOT_REFUNDABLE"
    assert refund(p).json()["status"] == "REFUNDED"
    assert balances(database) == (0, 0) and reconcile() == CLEAN


def test_concurrent_refunds_pay_back_once(paid, refund, database):
    p = paid()
    with ThreadPoolExecutor(8) as pool:
        codes = [r.status_code for r in pool.map(lambda _: refund(p, amount_cents=6000), range(8))]
    assert sorted(codes) == [200] + [409] * 7
    assert balances(database) == (4000, -4000)


def test_us_3_12_random_history_always_sums_to_zero(paid, refund, database):
    rng = random.Random(7)
    payments = [paid(f"ord_0000000{i}", rng.randrange(1, 9999)) for i in range(5)]
    for _ in range(40):
        refund(rng.choice(payments), amount_cents=rng.randrange(1, 4000))
    with database.factory() as s:
        left = s.scalar(select(func.sum(Payment.amount_cents - Payment.refunded_cents)))
        assert ledger.balance(s, "gateway") == left == -ledger.balance(s, "held")
        assert s.scalar(select(func.sum(Refund.amount_cents))) == s.scalar(select(func.sum(Payment.refunded_cents)))
    assert reconcile() == CLEAN


def test_us_3_12_ac3_reconcile_names_the_order(paid, database):
    p = paid()
    with database.factory() as s, s.begin():
        ref = s.get(Payment, p["id"]).provider_ref
        s.get(GatewayRecord, ref).amount_cents = 9900
    assert reconcile()["gateway_vs_payments"] == ["ord_00000001"]


def test_us_3_12_ac3_lost_ipn_is_reported_only_after_the_order_should_have_settled(client, create, database, chaos):
    chaos(SIM_DROP_IPN_RATE=1)
    p = create().json()
    client.post(f"/pay/{p['id']}", data={"result": "success"})
    assert reconcile() == CLEAN
    with database.factory() as s, s.begin():
        s.get(GatewayRecord, s.get(Payment, p["id"]).provider_ref).updated_at = datetime.now(timezone.utc) - timedelta(hours=1)
    assert reconcile()["gateway_vs_payments"] == ["ord_00000001"]


def test_backfill_covers_old_payments_once(paid, refund, database):
    paid()
    refund(paid("ord_00000002", 300))
    with database.engine.begin() as c:  # như dữ liệu trước lát 3: chưa có sổ cái
        c.execute(text("TRUNCATE ledger_entries, ledger_transactions, ledger_accounts, refunds"))
    assert reconcile()["charge_vs_payments"] == ["ord_00000001", "ord_00000002"]
    assert backfill() == 2 and backfill() == 0
    assert balances(database) == (10000, -10000) and reconcile() == CLEAN
