"""Số dư và rút tiền của người bán (US-3.13 AC3, AC4; US-3.15 AC3)."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from ecom_events import registry
from ecom_events.outbox import OutboxEvent
from payment_sim.reconcile import reconcile
from sqlalchemy import select


@pytest.fixture
def as_seller(idp):
    return lambda seller="a", **kw: idp.headers(f"user-{seller}", "payment-sim", **{
        "azp": "seller", "roles": ("buyer", "seller"), "seller_id": seller, **kw})


@pytest.fixture
def payout(client, as_seller):
    def _payout(amount, key=None, headers=None):
        return client.post("/v1/seller/payouts", json={"amount_cents": amount},
                           headers={**(headers or as_seller()), "Idempotency-Key": key or str(uuid.uuid4())})

    return _payout


@pytest.fixture
def balance(client, as_seller):
    return lambda seller="a": client.get("/v1/seller/balance", headers=as_seller(seller)).json()


@pytest.fixture
def sold(pay, emit):
    """Đơn $100 của shop a đã hoàn thành: còn 95 sau phí."""
    payment = pay(10000)
    emit("completed", [("a", 10000)])
    return payment


def test_us_3_13_seller_sees_held_available_and_paid_out(pay, emit, balance, payout, client, as_seller, create):
    pay(10000)
    emit("confirmed", [("a", 6000), ("b", 4000)])
    emit("confirmed", [("a", 800)], order="ord_00000002")  # COD chưa thu tiền: chưa giữ gì
    assert balance() == {"currency": "USD", "held_cents": 6000, "available_cents": 0, "paid_out_cents": 0}
    emit("completed", [("a", 6000), ("b", 4000)])
    assert payout(700).status_code == 201
    assert balance() == {"currency": "USD", "held_cents": 0, "available_cents": 5000, "paid_out_cents": 700}
    rows = client.get("/v1/seller/settlements?page_size=1", headers=as_seller()).json()
    more = client.get(f"/v1/seller/settlements?page_size=1&page_token={rows['next_page_token']}", headers=as_seller()).json()
    assert {r["order_id"]: (r["status"], r["fee_cents"], r["net_cents"]) for r in rows["items"] + more["items"]} == {
        "ord_00000001": ("RELEASED", 300, 5700), "ord_00000002": ("HELD", 0, 800)}


def test_us_3_13_ac3_two_withdrawals_at_once_pay_once(sold, payout, balance):
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: payout(9500), range(6)))
    assert codes == [201] + [409] * 5
    assert balance()["available_cents"] == 0 and not any(reconcile().values())


def test_same_key_pays_once(sold, payout, balance, database):
    key = str(uuid.uuid4())
    first, again = payout(500, key), payout(500, key)
    assert first.json() == again.json() and again.headers["idempotent-replayed"] == "true"
    assert balance()["paid_out_cents"] == 500
    with database.factory() as s:
        events = [registry.decode(e.topic, e.payload_avro) for e in s.scalars(select(OutboxEvent))]
    [event] = [e for e in events if e["event_type"] == "payment.payout.succeeded"]
    assert event["payload"]["seller_id"] == "a"


def test_us_3_13_ac4_other_shops_agents_and_buyers_are_refused(sold, payout, balance, client, as_seller, idp):
    assert balance("b")["available_cents"] == 0
    assert payout(1, headers=as_seller("b")).json()["code"] == "INSUFFICIENT_BALANCE"
    refused = {
        "agent": as_seller(azp="agent-seller", scope="seller:price:write"),
        "buyer": idp.headers("u1", "payment-sim"),
        "seller without a shop": as_seller(None),
        "service": as_seller(azp="svc-cart-order"),
    }
    for who, headers in refused.items():
        assert payout(1, headers=headers).status_code == 403, who
        for path in ("balance", "settlements", "payouts"):
            assert client.get(f"/v1/seller/{path}", headers=headers).status_code == 403, who
    # Không chỉ định được shop khác bằng body
    assert client.post("/v1/seller/payouts", json={"amount_cents": 1, "seller_id": "a"},
                       headers={**as_seller("b"), "Idempotency-Key": str(uuid.uuid4())}).status_code == 400


def test_failed_payout_keeps_the_balance(sold, payout, balance, chaos):
    chaos(SIM_PAYOUT_FAIL_RATE=1)
    assert payout(500).json()["status"] == "FAILED"
    assert balance()["available_cents"] == 9500 and not any(reconcile().values())


def test_us_3_15_ac3_refund_after_withdrawal_blocks_payouts_until_paid_back(sold, payout, balance, refund, pay, emit):
    payout(9500)
    refund(sold, amount_cents=4000, seller_id="a", return_id="ret_1")
    assert balance()["available_cents"] == -3800
    assert payout(1).json()["code"] == "INSUFFICIENT_BALANCE"
    pay(5000, "ord_00000002")
    emit("completed", [("a", 5000)], order="ord_00000002")
    assert balance()["available_cents"] == 950
    assert payout(950).status_code == 201 and not any(reconcile().values())
