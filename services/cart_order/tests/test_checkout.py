"""Checkout: 9 ca bắt buộc của TEST_STRATEGY mục 2 và các nhánh lỗi của saga."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from cart_order import saga
from cart_order.models import Order, Reservation, Shipment
from cart_order.saga import reconcile, settle_payments
from sqlalchemy import func, select


def count_orders(shop, status=None):
    with shop.database.factory() as s:
        stmt = select(func.count()).select_from(Order)
        return s.scalar(stmt.where(Order.status == status) if status else stmt)


def test_case_1_us_1_7_ac1_paid_order_is_confirmed(shop):
    shop.add(quantity=2)
    shop.add("var_b")
    r = shop.checkout(2250)
    body = r.json()
    assert r.status_code == 201 and body["status"] == "AWAITING_PAYMENT" and body["payment_redirect_url"]
    assert shop.stock() == (10, 2)
    assert shop.client.get("/v1/carts/me", headers=shop.auth()).json()["items"] == []
    shop.pay(body["order_id"])
    order = shop.order(body["order_id"])
    assert order["status"] == "CONFIRMED" and order["payment_redirect_url"] is None and order["expires_at"] is None
    assert [h["status"] for h in order["history"]] == ["PENDING", "AWAITING_PAYMENT", "CONFIRMED"]
    assert shop.stock() == (8, 0) and shop.stock("var_b") == (9, 0)
    assert shop.event_names("order.") == ["order.placed", "order.confirmed"]
    assert shop.event_names("inventory.") == ["stock.reserved"] * 2 + ["stock.committed"] * 2


def test_case_2_us_1_8_ac2_out_of_stock_is_rejected(shop):
    from cart_order.models import Stock

    shop.add("var_a", 2)
    shop.add("var_b", 3)
    with shop.database.factory() as s, s.begin():
        s.get(Stock, "var_b").on_hand = 1
    key = str(uuid.uuid4())
    r = shop.checkout(2750, key=key)
    assert r.status_code == 409 and r.json()["code"] == "OUT_OF_STOCK"
    assert r.json()["errors"] == [{"field": "var_b", "code": "OUT_OF_STOCK", "available": 1}]
    assert count_orders(shop, "REJECTED") == 1 and shop.payments.creates == 0
    assert shop.stock() == (10, 0)  # dòng đã giữ được của var_a cũng được nhả
    assert shop.event_names() == ["order.placed", "order.rejected"]
    cart = shop.client.get("/v1/carts/me", headers=shop.auth()).json()
    assert {i["variant_id"]: i["availability"] for i in cart["items"]} == {"var_a": "IN_STOCK", "var_b": "LOW_STOCK"}
    again = shop.checkout(2750, key=key)
    assert again.status_code == 409 and again.headers["idempotent-replayed"] == "true" and count_orders(shop) == 1


def test_case_3_us_1_10_ac1_failed_payment_releases_stock_and_can_retry(shop):
    order_id = shop.buy(quantity=3)
    assert shop.stock() == (10, 3)
    shop.pay(order_id, "failed")
    order = shop.order(order_id)
    assert order["status"] == "CANCELLED" and order["cancel_reason"] == "PAYMENT_FAILED"
    assert shop.stock() == (10, 0) and order["refund_status"] == "NONE"
    for _ in range(2):  # bấm "Thanh toán lại" hai lần không nhân đôi số lượng
        r = shop.client.post("/v1/carts/me:restore", headers=shop.auth(), json={"order_id": order_id})
        assert [(i["variant_id"], i["quantity"]) for i in r.json()["items"]] == [("var_a", 3)]


def test_case_4_us_1_9_ac1_same_key_same_order(shop):
    shop.add()
    key = str(uuid.uuid4())
    first, second = shop.checkout(1000, key=key), shop.checkout(1000, key=key)
    assert first.json() == second.json() and second.headers["idempotent-replayed"] == "true"
    assert count_orders(shop) == 1 and shop.payments.creates == 1 and shop.stock() == (10, 1)
    other = shop.checkout(999, key=key)
    assert other.status_code == 409 and other.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    shop.add(user="u2")
    assert shop.checkout(1000, user="u2", key=key).json()["order_id"] != first.json()["order_id"]


def test_case_4_double_click_in_parallel(shop):
    shop.add()
    key, barrier = str(uuid.uuid4()), threading.Barrier(5)

    def click(_):
        barrier.wait()
        return shop.checkout(1000, key=key)

    with ThreadPoolExecutor(5) as pool:
        responses = list(pool.map(click, range(5)))
    assert [r.status_code for r in responses] == [201] * 5
    assert len({r.json()["order_id"] for r in responses}) == 1
    assert count_orders(shop) == 1 and len(shop.payments.by_order) == 1 and shop.stock() == (10, 1)


def test_case_5_7_c10_us_1_9_ac2_duplicate_events_confirm_once(shop):
    order_id = shop.buy()
    event = shop.payment_event(order_id)
    assert [shop.deliver(event) for _ in range(3)] == ["processed", "duplicate", "duplicate"]
    shop.pay(order_id)  # cùng kết quả nhưng event_id khác
    assert shop.stock() == (9, 0) and shop.event_names("order.").count("order.confirmed") == 1


def test_case_6_relay_crash_does_not_lose_events(shop):
    from ecom_events.outbox import OutboxEvent
    from ecom_events.relay import OutboxRelay

    shop.buy()
    total = len(shop.events())

    class Broker:
        def __init__(self, crash):
            self.crash, self.topics = crash, []

        def produce(self, topic, **kw):
            self.topics.append(topic)

        def flush(self, _):
            if self.crash:
                raise RuntimeError("relay chết sau khi gửi, trước khi đánh dấu")
            return 0

    schemas = SimpleNamespace(frame=lambda _topic, value: value)
    with pytest.raises(RuntimeError):
        OutboxRelay(shop.database.factory, Broker(True), schemas).run_once()
    broker = Broker(False)
    assert OutboxRelay(shop.database.factory, broker, schemas).run_once() == total == len(broker.topics)
    with shop.database.factory() as s:
        assert s.scalar(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.published_at.is_(None))) == 0


def test_case_8_us_1_10_ac2_lost_ipn_paid_order_is_not_cancelled(shop):
    paid, unpaid = shop.buy(), shop.buy()
    shop.payment_event(paid)  # khách đã trả, event không tới
    shop.expire(paid)
    shop.expire(unpaid)
    assert shop.order(paid)["status"] == "CONFIRMED"
    late = shop.order(unpaid)
    assert late["status"] == "CANCELLED" and late["cancel_reason"] == "EXPIRED"
    assert shop.stock() == (9, 0)


def test_expiry_waits_when_payment_service_is_down(shop):
    order_id = shop.buy()
    shop.payments.down = True
    assert shop.expire(order_id) == 0 and shop.order(order_id)["status"] == "AWAITING_PAYMENT"
    shop.payments.down = False
    assert shop.expire(order_id) == 1 and shop.stock() == (10, 0)


def test_case_9_us_1_8_ac1_fifty_buyers_ten_items(shop):
    users = [f"u{i}" for i in range(50)]
    for u in users:
        assert shop.add(user=u).status_code == 200
    with ThreadPoolExecutor(50) as pool:
        codes = list(pool.map(lambda u: shop.checkout(1000, user=u).status_code, users))
    assert codes.count(201) == 10 and codes.count(409) == 40
    assert shop.stock() == (10, 10)
    for order_id in list(shop.payments.by_order):
        shop.pay(order_id)
    assert count_orders(shop, "CONFIRMED") == 10 and shop.stock() == (0, 0)


def test_carts_in_opposite_order_do_not_deadlock(shop):
    from cart_order.models import Stock

    with shop.database.factory() as s, s.begin():
        s.get(Stock, "var_a").on_hand = s.get(Stock, "var_b").on_hand = 100
    users = [f"u{i}" for i in range(20)]
    for i, u in enumerate(users):
        for v in ("var_a", "var_b") if i % 2 else ("var_b", "var_a"):
            shop.add(v, user=u)
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(lambda u: shop.checkout(1250, user=u).status_code, users))
    assert codes == [201] * 20 and shop.stock() == shop.stock("var_b") == (100, 20)


def test_crash_before_payment_resumes_with_same_key_or_expires(shop):
    """Chết giữa lúc giữ hàng và gọi thanh toán: đơn ở PENDING, không được giữ hàng mãi."""
    shop.payments.down = True
    keys = [str(uuid.uuid4()), str(uuid.uuid4())]
    for key in keys:
        shop.add()
        r = shop.checkout(1000, key=key)
        assert r.status_code == 503 and r.json()["code"] == "PAYMENT_UNAVAILABLE"
    assert count_orders(shop, "PENDING") == 2 and shop.stock() == (10, 2)
    shop.payments.down = False
    resumed = shop.checkout(1000, key=keys[0])
    assert resumed.status_code == 201 and resumed.json()["status"] == "AWAITING_PAYMENT"
    with shop.database.factory() as s:
        stuck = s.scalar(select(Order.id).where(Order.status == "PENDING"))
    shop.expire(stuck)
    assert shop.order(stuck)["status"] == "CANCELLED" and shop.stock() == (10, 1)
    assert shop.checkout(1000, key=keys[1]).json()["status"] == "CANCELLED"


def test_money_arriving_after_cancel_is_refunded(shop):
    order_id = shop.buy()
    event = shop.payment_event(order_id, settle=False)
    assert shop.cancel(order_id).json()["status"] == "CANCELLED"
    shop.payments.by_order[order_id]["status"] = "SUCCEEDED"
    shop.deliver(event)
    assert shop.order(order_id)["refund_status"] == "PENDING"
    shop.payments.down = True
    assert settle_payments() == 0
    shop.payments.down = False
    assert settle_payments() == 1 and settle_payments() == 0
    order = shop.order(order_id)
    assert order["status"] == "CANCELLED" and order["refund_status"] == "DONE" and shop.payments.refunds == [order_id]


def test_wrong_amount_never_confirms(shop):
    order_id = shop.buy()
    shop.payments.by_order[order_id]["amount_cents"] = 1
    shop.pay(order_id)
    assert shop.order(order_id)["status"] == "AWAITING_PAYMENT"


def test_c3_us_1_7_ac3_price_change_is_shown_before_ordering(shop, catalog):
    shop.add()
    catalog.prices["var_a"] = 1200
    r = shop.checkout(1000)
    assert r.status_code == 409 and r.json()["code"] == "PRICE_CHANGED" and r.json()["errors"][0]["value"] == 1200
    assert count_orders(shop) == 0
    ok = shop.checkout(1200)
    assert ok.json()["total_cents"] == 1200
    catalog.prices["var_a"] = 5000  # đơn giữ giá lúc đặt
    assert shop.order(ok.json()["order_id"])["items"][0]["unit_price_cents"] == 1200


def test_unavailable_or_empty_cart(shop, catalog):
    assert shop.checkout(0).json()["code"] == "CART_EMPTY"
    shop.add()
    del catalog.prices["var_a"]
    assert shop.checkout(1000).json()["code"] == "ITEM_UNAVAILABLE"
    assert shop.client.get("/v1/carts/me", headers=shop.auth()).json()["items"][0]["availability"] == "OUT_OF_STOCK"


def test_cod_is_confirmed_then_collected_on_delivery(shop):
    order_id = shop.buy(method="cod")
    order = shop.order(order_id)
    assert order["status"] == "CONFIRMED" and shop.payments.creates == 0 and shop.stock() == (9, 0)
    ops = shop.auth("ops-1", roles=("ops",))
    assert shop.client.post(f"/v1/orders/{order_id}:deliver", headers=ops).json()["code"] == "INVALID_TRANSITION"
    for step in ("ship", "ship", "deliver"):
        assert shop.client.post(f"/v1/orders/{order_id}:{step}", headers=ops).status_code == 200
    assert shop.payments.by_order[order_id]["status"] == "SUCCEEDED"
    with shop.database.factory() as s:
        assert s.get(Order, order_id).payment_id
    assert shop.cancel(order_id).json()["code"] == "NOT_CANCELLABLE"
    assert shop.event_names("order.") == ["order.placed", "order.confirmed", "order.shipped", "order.delivered"]


def test_c7_limit_on_unpaid_orders(shop):
    for _ in range(3):
        shop.buy()
    shop.add()
    r = shop.checkout(1000)
    assert r.status_code == 429 and r.headers["retry-after"]


def test_reconcile_flags_mismatch(shop):
    from datetime import datetime, timedelta, timezone

    good, bad = shop.buy(), shop.buy()
    shop.pay(good)
    shop.pay(bad)
    shop.payments.by_order[bad]["status"] = "REFUNDED"
    assert reconcile() == []  # vừa đổi xong thì chưa xét
    with shop.database.factory() as s, s.begin():
        for o in s.scalars(select(Order)):
            o.updated_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    assert reconcile() == [bad]


def test_auto_shipping(shop, monkeypatch):
    from datetime import datetime, timezone

    from cart_order import saga
    from cart_order.settings import OrderSettings

    order_id = shop.buy(method="cod")
    assert saga.simulate_shipping() == 0  # mặc định tắt
    monkeypatch.setattr(saga, "get_settings", lambda: OrderSettings(auto_ship_seconds=60, auto_deliver_seconds=60))
    for expected in ("SHIPPED", "DELIVERED"):
        with shop.database.factory() as s, s.begin():
            s.get(Order, order_id).updated_at = s.get(Shipment, (order_id, "s-1")).created_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        saga.simulate_shipping()
        assert shop.order(order_id)["status"] == expected


def test_database_refuses_oversell(shop):
    from cart_order.models import Stock
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), shop.database.factory() as s, s.begin():
        s.get(Stock, "var_a").reserved = 11


def test_reservations_follow_order(shop):
    order_id = shop.buy()
    shop.pay(order_id)
    shop.cancel(order_id)
    with shop.database.factory() as s:
        assert s.scalars(select(Reservation.status)).all() == ["RELEASED"]


def fulfil(shop, order_id):
    ops = shop.auth("ops-1", roles=("ops",))
    for step in ("ship", "deliver"):
        assert shop.client.post(f"/v1/orders/{order_id}:{step}", headers=ops).status_code == 200


def complete(shop, order_id, key=None, **auth):
    return shop.client.post(f"/v1/orders/{order_id}:complete",
                            headers={**shop.auth(**auth), "Idempotency-Key": key or str(uuid.uuid4())})


def test_us_3_13_ac1_customer_confirms_receipt(shop):
    order_id = shop.buy()
    shop.pay(order_id)
    assert complete(shop, order_id).json()["code"] == "NOT_DELIVERED"
    fulfil(shop, order_id)
    assert complete(shop, order_id, user="u2").status_code == 404
    assert complete(shop, order_id, azp="agent-buyer").json()["code"] == "USER_TOKEN_REQUIRED"
    key = str(uuid.uuid4())
    assert complete(shop, order_id, key).json()["status"] == "COMPLETED"
    assert complete(shop, order_id, key).headers["idempotent-replayed"] == "true"
    assert complete(shop, order_id).json()["status"] == "COMPLETED"
    [event] = shop.events("order.order.completed")
    assert event["payload"]["items"][0]["seller_id"] == "s-1"
    with shop.database.factory() as s, s.begin():
        s.get(Order, order_id).updated_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
    assert reconcile() == []


def test_us_3_13_ac1_order_completes_after_four_days(shop):
    order_id = shop.buy(method="cod")
    fulfil(shop, order_id)
    for days, moved in ((3.9, 0), (4.1, 1)):
        with shop.database.factory() as s, s.begin():
            s.get(Order, order_id).delivered_at = datetime.now(timezone.utc) - timedelta(days=days)
        assert saga.complete_orders() == moved
    assert shop.order(order_id)["status"] == "COMPLETED"


def test_cod_money_is_recorded_even_if_the_order_completed_first(shop):
    order_id = shop.buy(method="cod")
    shop.payments.down = True
    fulfil(shop, order_id)
    assert complete(shop, order_id).status_code == 200
    shop.payments.down = False
    assert settle_payments() == 1
    assert shop.payments.by_order[order_id]["status"] == "SUCCEEDED"
