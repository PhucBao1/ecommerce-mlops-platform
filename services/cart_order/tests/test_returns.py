"""Trả hàng (US-3.13 AC2, US-3.14, US-3.15)."""

import random
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from cart_order import returns, saga
from cart_order.models import Order, Return
from cart_order.settings import OrderSettings
from test_coupons import coupon, seller  # noqa: F401  (fixture)

DAY = timedelta(days=1)


class Returns:
    def __init__(self, shop, database):
        self.shop, self.database = shop, database

    def post(self, path, body=None, key=None, headers=None):
        return self.shop.client.post(path, json=body, headers={**(headers or self.shop.auth()), "Idempotency-Key": key or str(uuid.uuid4())})

    def ask(self, order_id, user="u1", key=None, kind="RETURN", **items):
        return self.post(f"/v1/orders/{order_id}/returns", {"items": [{"variant_id": v, "quantity": q} for v, q in items.items()],
                                                            "kind": kind, "reason": "defective", "note": "Hỏng, gọi 0900000000"}, key, self.shop.auth(user))

    def buyer(self, action, return_id, user="u1", key=None):
        return self.post(f"/v1/returns/{return_id}:{action}", headers=self.shop.auth(user), key=key)

    def seller(self, action, return_id, body=None, as_="s-1", key=None, **claims):
        headers = self.shop.auth("seller-user", **{"azp": "seller", "roles": ("seller",), "seller_id": as_, **claims})
        return self.post(f"/v1/seller/returns/{return_id}:{action}", body, key, headers)

    def ops(self, return_id, **body):
        return self.post(f"/v1/internal/returns/{return_id}:resolve", body, headers=self.shop.auth("boss", azp="ops", roles=("ops",)))

    def get(self, return_id):
        with self.database.factory() as s:
            return s.get(Return, return_id)

    def age(self, model, id_, **fields):
        with self.database.factory() as s, s.begin():
            for name, delta in fields.items():
                setattr(s.get(model, id_), name, datetime.now(timezone.utc) + delta)

    def delivered(self, total, method="simulated", **body):
        """Đặt giỏ hiện tại, trả tiền, giao."""
        order_id = self.shop.checkout(total, method=method, **body).json()["order_id"]
        if method == "simulated":
            self.shop.deliver(self.shop.payment_event(order_id))
        for step in ("ship", "deliver"):
            assert self.shop.client.post(f"/v1/orders/{order_id}:{step}", headers=self.shop.auth("boss", azp="ops", roles=("ops",))).status_code == 200
        return order_id


@pytest.fixture
def rma(shop, database):
    return Returns(shop, database)


@pytest.fixture
def order(rma, shop):
    """Đã giao: var_a × 3 giá 1000, var_b × 1 giá 250."""
    shop.add("var_a", 3)
    shop.add("var_b", 1)
    return rma.delivered(3250)


def test_us_3_14_ac1_request_carries_the_price_paid(rma, order, shop, catalog):
    catalog.prices["var_a"] = 9999  # giá hiện tại không liên quan
    r = rma.ask(order, var_a=2).json()
    assert (r["status"], r["refund_cents"], r["items"][0]["quantity"]) == ("REQUESTED", 2000, 2)
    detail = shop.order(order)
    assert detail["returnable"] == [{"variant_id": "var_a", "quantity": 1}, {"variant_id": "var_b", "quantity": 1}]
    [event] = shop.events("order.return.requested")
    assert event["payload"]["refund_cents"] == 2000 and "0900000000" not in str(event)


def test_us_3_14_ac2_closed_after_15_days(rma, order, shop):
    rma.age(Order, order, delivered_at=-15 * DAY + timedelta(minutes=1))
    assert shop.order(order)["returnable"]
    rma.age(Order, order, delivered_at=-15 * DAY)
    r = rma.ask(order, var_a=1)
    assert (r.status_code, r.json()["code"]) == (409, "RETURN_WINDOW_CLOSED") and shop.order(order)["returnable"] == []


@pytest.mark.parametrize("seed", range(4))
def test_us_3_14_ac3_returning_everything_gives_back_exactly_what_was_paid(rma, shop, coupon, catalog, seed):  # noqa: F811
    catalog.prices |= {"var_a": 333, "var_b": 101}
    coupon("ODD", status=400)
    coupon("ODDS", value=7)
    shop.add("var_a", 7)
    shop.add("var_b", 3)
    paid = 2634 - 184
    order_id = rma.delivered(paid, coupon_code="ODDS")
    units, rng = ["var_a"] * 7 + ["var_b"] * 3, random.Random(seed)
    rng.shuffle(units)
    for n, unit in enumerate(units):
        r = rma.ask(order_id, **{unit: 1}).json()
        if n in (2, 5):  # rút lại rồi xin lại không làm lệch tổng
            assert rma.buyer("cancel", r["id"]).status_code == 200
            r = rma.ask(order_id, **{unit: 1}).json()
        rma.seller("receive", r["id"], {"condition": "damaged"}) if rma.seller("approve", r["id"]).status_code == 200 else None
    payment = shop.payments.by_order[order_id]
    assert (payment["refunded_cents"], payment["status"]) == (paid, "REFUNDED") and shop.order(order_id)["returnable"] == []
    rma.age(Order, order_id, updated_at=-DAY)
    assert saga.reconcile() == []


def test_us_3_14_ac4_two_requests_for_the_same_goods(rma, shop):
    shop.add("var_a", 2)
    order_id = rma.delivered(2000)
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: rma.ask(order_id, var_a=2), range(5)))
    assert codes == [201] + [409] * 4


def test_same_key_makes_one_request(rma, order):
    key = str(uuid.uuid4())
    assert rma.ask(order, key=key, var_a=1).json() == rma.ask(order, key=key, var_a=1).json()
    assert rma.ask(order, var_a=3).json()["code"] == "RETURN_QUANTITY_EXCEEDED"


def test_us_3_15_ac1_silence_means_approved_after_two_days(rma, order):
    ret = rma.ask(order, var_a=1).json()["id"]
    assert returns.advance_returns() == 0
    rma.age(Return, ret, deadline_at=-timedelta(seconds=1))
    assert returns.advance_returns() == 1 and rma.get(ret).status == "APPROVED"


@pytest.mark.parametrize("condition,left", [("resellable", 9), ("damaged", 7)])
def test_us_3_15_ac2_receiving_refunds_and_restocks_good_items(rma, order, shop, condition, left):
    ret = rma.ask(order, var_a=2).json()["id"]
    rma.seller("approve", ret)
    assert rma.buyer("send", ret).json()["status"] == "SENT"
    key = str(uuid.uuid4())
    for _ in range(3):
        assert rma.seller("receive", ret, {"condition": condition}, key=key).status_code == 200
    assert rma.seller("receive", ret, {"condition": condition}).json()["code"] == "INVALID_TRANSITION"
    assert shop.stock()[0] == left and rma.get(ret).status == "REFUNDED"
    assert shop.payments.by_order[order]["returns"] == {ret: ("s-1", 2000)}
    assert shop.event_names("order.return") == ["return.requested", "return.approved", "return.refunded"]


def test_refund_only_skips_shipping_and_stock(rma, order, shop):
    ret = rma.ask(order, kind="REFUND_ONLY", var_b=1).json()["id"]
    assert rma.seller("approve", ret).json()["status"] == "REFUNDING"
    assert rma.get(ret).status == "REFUNDED" and shop.stock("var_b")[0] == 9


def test_gateway_down_keeps_the_refund_pending_until_the_job_succeeds(rma, order, payments):
    ret = rma.ask(order, kind="REFUND_ONLY", var_a=1).json()["id"]
    payments.down = True
    rma.seller("approve", ret)
    assert returns.settle_returns() == 0 and rma.get(ret).status == "REFUNDING"
    payments.down = False
    assert returns.settle_returns() == 1 and returns.settle_returns() == 0 and rma.get(ret).status == "REFUNDED"


def test_cod_waits_until_the_cash_is_recorded(rma, shop, database):
    shop.add()
    order_id = rma.delivered(1000, method="cod")
    with database.factory() as s, s.begin():
        s.get(Order, order_id).payment_id = None
    shop.payments.by_order.clear()
    ret = rma.ask(order_id, kind="REFUND_ONLY", var_a=1).json()["id"]
    rma.seller("approve", ret)
    assert rma.get(ret).status == "REFUNDING"
    saga.settle_payments()
    assert returns.settle_returns() == 1


def test_us_3_13_ac2_open_return_blocks_completion(rma, order, shop):
    ret = rma.ask(order, var_a=1).json()["id"]
    rma.age(Order, order, delivered_at=-5 * DAY)
    assert saga.complete_orders() == 0
    assert rma.post(f"/v1/orders/{order}:complete").json()["code"] == "RETURN_OPEN"
    rma.buyer("cancel", ret)
    assert saga.complete_orders() == 1 and shop.order(order)["status"] == "COMPLETED"
    assert rma.ask(order, var_a=1).status_code == 201  # đã hoàn thành vẫn trả được trong 15 ngày


def test_reject_escalate_resolve(rma, order, shop):
    ret = rma.ask(order, var_a=1).json()["id"]
    assert rma.seller("reject", ret, {"note": "  "}).status_code == 400
    assert rma.seller("reject", ret, {"note": "Hàng đã dùng"}).json()["seller_note"] == "Hàng đã dùng"
    assert rma.ask(order, var_a=3).json()["code"] == "RETURN_QUANTITY_EXCEEDED"  # phải khiếu nại, không gửi lại từ đầu
    assert rma.buyer("escalate", ret).json()["status"] == "ESCALATED"
    assert rma.seller("approve", ret).status_code == 409
    assert rma.ops(ret, refund=True, condition="resellable").status_code == 200
    assert rma.get(ret).status == "REFUNDED" and shop.stock()[0] == 8


def test_late_escalation_and_ops_refusal(rma, order):
    ret = rma.ask(order, var_a=1).json()["id"]
    rma.seller("reject", ret, {"note": "Không đúng lý do"})
    rma.age(Return, ret, deadline_at=-DAY)
    assert rma.buyer("escalate", ret).json()["code"] == "NOT_ESCALATABLE"
    rma.age(Return, ret, deadline_at=DAY)
    rma.buyer("escalate", ret)
    assert rma.ops(ret, refund=False).json()["status"] == "CLOSED"


def test_deadlines_after_approval(rma, order, shop, monkeypatch):
    monkeypatch.setattr(returns, "get_settings", lambda: OrderSettings(manual_ship_sellers="s-1"))
    lazy, sent = (rma.ask(order, **{v: 1}).json()["id"] for v in ("var_a", "var_b"))
    for ret in (lazy, sent):
        rma.seller("approve", ret)
    rma.buyer("send", sent)
    for ret in (lazy, sent):
        rma.age(Return, ret, deadline_at=-DAY)
    assert returns.advance_returns() == 2
    returns.settle_returns()
    assert (rma.get(lazy).status, rma.get(sent).status) == ("CANCELLED", "REFUNDED")
    assert shop.stock("var_b")[0] == 9  # không ai kiểm hàng thì không cộng kho


def test_unattended_shops_answer_like_simulated_shipping(rma, order, monkeypatch, shop):
    ret = rma.ask(order, var_a=1).json()["id"]
    rma.age(Return, ret, updated_at=-timedelta(minutes=5))
    monkeypatch.setattr(returns, "get_settings", lambda: OrderSettings(auto_return_seconds=60, manual_ship_sellers="s-1"))
    assert returns.advance_returns() == 0
    monkeypatch.setattr(returns, "get_settings", lambda: OrderSettings(auto_return_seconds=60))
    assert returns.advance_returns() == 1
    rma.buyer("send", ret)
    rma.age(Return, ret, updated_at=-timedelta(minutes=5))
    assert returns.advance_returns() == 1 and shop.stock()[0] == 8


def test_each_request_is_for_one_shop(rma, shop, catalog):
    catalog.sellers["var_b"] = "s-2"
    shop.add("var_a", 1)
    shop.add("var_b", 1)
    order_id = rma.delivered(1250)
    assert rma.ask(order_id, var_a=1, var_b=1).json()["code"] == "RETURN_ONE_SHOP"
    ret = rma.ask(order_id, var_b=1).json()["id"]
    assert rma.seller("approve", ret).status_code == 404  # shop khác
    assert rma.seller("approve", ret, as_="s-2").status_code == 200


def test_who_may_do_what(rma, order, shop, client):
    shop.add(user="u1")
    fresh = shop.checkout(1000).json()["order_id"]
    assert rma.ask(fresh, var_a=1).json()["code"] == "NOT_DELIVERED"
    assert rma.ask(order, user="u2", var_a=1).status_code == 404
    assert rma.ask(order, var_x=1).status_code == 400
    ret = rma.ask(order, var_a=1).json()["id"]
    assert rma.buyer("cancel", ret, user="u2").status_code == 404
    assert client.get("/v1/returns", headers=shop.auth("u2")).json()["items"] == []
    assert rma.seller("approve", ret, azp="agent-seller", scope="order:read").status_code == 403
    assert rma.post(f"/v1/internal/returns/{ret}:resolve", {"refund": True}).status_code == 403
    agent = shop.auth("seller-user", azp="agent-seller", roles=("seller",), seller_id="s-1", scope="order:read")
    [seen] = client.get("/v1/seller/returns?status=REQUESTED", headers=agent).json()["items"]
    assert seen["id"] == ret and seen["note"] is None  # ghi chú của khách không vào prompt
