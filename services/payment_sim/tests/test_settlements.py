"""Nhả tiền cho người bán, phí sàn, hoàn tiền trước và sau khi đơn hoàn thành (US-3.13 AC1, US-3.15 AC3)."""

import random
import uuid
from types import SimpleNamespace

import pytest
from ecom_events.consumer import HANDLERS, EventProcessor
from ecom_events.envelope import Actor, build_envelope
from payment_sim import ledger
from payment_sim.models import OrderSettlement
from payment_sim.reconcile import reconcile
from payment_sim.settlements import release_due
from sqlalchemy import select

ORDER = "ord_00000001"


@pytest.fixture
def emit(database, client):
    """Đưa event của cart-order qua đúng consumer idempotent."""

    def _emit(name, sellers, order=ORDER, envelope=None):
        items = [{"variant_id": f"v{i}", "product_id": f"p{i}", "category_id": None, "seller_id": s, "quantity": 1,
                  "unit_price_cents": cents} for i, (s, cents) in enumerate(sellers)]
        envelope = envelope or build_envelope(f"order.order.{name}.v1", {
            "order_id": order, "status": name.upper(), "total_cents": sum(c for _, c in sellers), "currency": "USD",
            "payment_method": "simulated", "reason": None, "items": items},
            producer="cart-order", actor=Actor(type="system", id="cart-order"), user_id="u1")
        topic = f"order.order.{name}.v1"
        [handler] = [h for h in HANDLERS if h.topic == topic]
        dlq = SimpleNamespace(produce=lambda *a, **k: pytest.fail(f"vào DLQ: {k}"), flush=lambda *_: 0)
        EventProcessor(handler, SimpleNamespace(decode=lambda *_: envelope), dlq, session_factory=database.factory,
                       backoff=()).process(topic, None, b"")
        return envelope

    return _emit


@pytest.fixture
def pay(client, create):
    def _pay(amount, order=ORDER):
        payment = create(order, amount).json()
        client.post(f"/pay/{payment['id']}", data={"result": "success"})
        return payment

    return _pay


@pytest.fixture
def refund(client, service):
    return lambda payment, **body: client.post(f"/v1/payments/{payment['id']}:refund", json=body,
                                               headers={**service, "Idempotency-Key": str(uuid.uuid4())})


def money(database, seller="a"):
    """(đang giữ, phải trả người bán, phí sàn) — số dương là sàn đang nợ hoặc đã thu."""
    with database.factory() as s:
        return tuple(-ledger.balance(s, *k) for k in (("held", None), ("seller", seller), ("fee", None)))


def clean():
    return not any(reconcile().values())


def test_us_3_13_ac1_completed_order_releases_money_minus_fee(pay, emit, database):
    pay(10000)
    emit("confirmed", [("a", 10000)])
    assert money(database) == (10000, 0, 0)
    envelope = emit("completed", [("a", 10000)])
    emit("completed", [], envelope=envelope)  # event gửi trùng
    emit("completed", [("a", 10000)])  # cùng việc, event khác mã
    assert money(database) == (0, 9500, 500) and clean()


def test_each_seller_gets_their_own_part_and_fee_rounds_down(pay, emit, database):
    pay(1019 + 500 + 7)
    emit("completed", [("a", 1019), ("b", 500), (None, 7)])  # không cần event confirmed tới trước
    assert money(database, "a")[1] == 1019 - 50 and money(database, "b")[1] == 475
    assert money(database, "house")[1] == 7 and clean()


def test_cod_money_arriving_after_completion_is_released_by_the_job(create, emit, database):
    emit("completed", [("a", 1000)])
    assert release_due() == 0
    create(provider="cod", amount=1000)
    assert release_due() == 1 and release_due() == 0
    assert money(database) == (0, 950, 50) and clean()


def test_cancelled_order_never_pays_the_seller(pay, emit, refund, database):
    p = pay(1000)
    emit("cancelled", [("a", 1000)])
    emit("confirmed", [("a", 1000)])  # hai topic khác nhau, tới sai thứ tự
    assert refund(p).json()["status"] == "REFUNDED"
    with database.factory() as s:
        [row] = s.scalars(select(OrderSettlement))
        assert (row.status, row.refunded_cents) == ("CANCELLED", 1000)
    assert money(database) == (0, 0, 0) and clean()


def test_refund_before_completion_comes_from_held_money(pay, emit, refund, database):
    p = pay(10000)
    emit("confirmed", [("a", 10000)])
    assert refund(p, amount_cents=4000).json()["code"] == "NOT_REFUNDABLE"  # phải nói rõ của người bán nào
    assert refund(p, amount_cents=4000, seller_id="b").json()["code"] == "NOT_REFUNDABLE"
    assert refund(p, amount_cents=4000, seller_id="a", return_id="ret_1").status_code == 200
    assert money(database) == (6000, 0, 0)
    emit("completed", [("a", 10000)])
    assert money(database) == (0, 5700, 300) and clean()


def test_us_3_15_ac3_refund_after_completion_is_shared_with_the_seller(pay, emit, refund, database):
    p = pay(10000)
    emit("completed", [("a", 10000)])
    refund(p, amount_cents=4000, seller_id="a", return_id="ret_1")
    assert money(database) == (0, 5700, 300)
    refund(p, amount_cents=6000, seller_id="a", return_id="ret_2")
    assert money(database) == (0, 0, 0) and clean()


def test_us_3_12_random_mix_never_loses_a_cent(pay, emit, refund, database):
    rng = random.Random(11)
    orders = {}
    for i in range(6):
        order = f"ord_0000001{i}"
        sellers = [("a", rng.randrange(1, 9999)), ("b", rng.randrange(1, 9999))]
        orders[order] = (pay(sum(c for _, c in sellers), order), sellers)
    for step in range(80):
        order = rng.choice(list(orders))
        payment, sellers = orders[order]
        if step % 8 == 0:
            emit("completed", sellers, order)
        else:
            refund(payment, amount_cents=rng.randrange(1, 3000), seller_id=rng.choice("ab"))
    with database.factory() as s:
        assert sum(ledger.balance(s, k) for k in ("gateway", "held", "seller", "fee")) == 0
        for row in s.scalars(select(OrderSettlement)):
            assert row.fee_cents == ((row.gross_cents - row.refunded_cents) * 500 // 10000 if row.status == "RELEASED" else 0)
        released = s.scalars(select(OrderSettlement).where(OrderSettlement.status == "RELEASED")).all()
        for seller in "ab":
            assert -ledger.balance(s, "seller", seller) == sum(
                r.gross_cents - r.refunded_cents - r.fee_cents for r in released if r.seller_id == seller)
    assert clean()
