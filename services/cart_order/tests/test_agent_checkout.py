"""US-2.5: agent đặt đơn trong hạn mức (chế độ 4)."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

OPEN = "mnd_" + "a" * 32


@pytest.fixture
def place(shop, delegations, mandates):
    delegations.current = 4
    mandates.limits[OPEN] = 2500

    def _place(total=1000, key=None, headers=None, **body):
        return shop.client.post("/v1/checkout:by-mandate", json={"mandate_id": OPEN, "expected_total_cents": total, **body},
                                headers={**(headers or shop.agent("checkout:request")), "Idempotency-Key": key or str(uuid.uuid4())})
    return _place


def holds(shop):
    with shop.database.engine.connect() as c:
        return [r[0] for r in c.execute(text("SELECT status FROM mandate_holds ORDER BY created_at"))]


def run_job(shop):
    from cart_order.agent_checkout import release_mandates

    with shop.database.engine.begin() as c:
        c.execute(text("UPDATE mandate_holds SET created_at = created_at - interval '5 minutes'"))
    return release_mandates()


def test_us_2_5_ac1_order_is_placed_with_closed_mandate(shop, place, mandates):
    """# US-2.5 AC1"""
    shop.add()
    r = place()
    assert r.status_code == 201, r.text
    order = shop.order(r.json()["order_id"])
    assert (order["status"], order["payment_method"], order["placed_by_agent"]) == ("CONFIRMED", "cod", True)
    assert order["mandate_id"] == f"mnd_{order['id'][4:]}" and order["shipping"]["province"] == "Hà Nội"
    confirmed = shop.events("order.order.confirmed")[0]
    assert confirmed["actor"] == {"type": "agent", "id": "agent-buyer", "on_behalf_of": "u1"}  # notification dựa vào đây
    assert mandates.calls[0]["items"][0]["category_ids"] == ["root", "home"]
    assert shop.stock() == (9, 0) and holds(shop) == ["PLACED"]
    seen_by_agent = shop.client.get(f"/v1/orders/{order['id']}", headers=shop.agent("order:read")).json()
    assert seen_by_agent["shipping"] is None


def test_us_2_5_ac2_over_limit_gives_reason_and_places_nothing(shop, place):
    """# US-2.5 AC2"""
    shop.add(quantity=3)
    r = place(3000)
    assert r.status_code == 403 and r.json()["errors"][0]["code"] == "ORDER_LIMIT"
    assert shop.events("order.") == [] and shop.stock() == (10, 0) and holds(shop) == ["RELEASED"]


def test_us_2_5_ac3_second_order_is_refused(shop, place):
    """# US-2.5 AC3"""
    shop.add()
    assert place().status_code == 201
    shop.add()
    assert place().json()["code"] == "MANDATE_USED"


def test_us_2_5_ac4_out_of_stock_gives_the_mandate_back(shop, place, mandates):
    """# US-2.5 AC4"""
    shop.add("var_b")
    with shop.database.engine.begin() as c:
        c.execute(text("UPDATE stock SET on_hand = 0 WHERE variant_id = 'var_b'"))
    key = str(uuid.uuid4())
    assert place(250, key=key).json()["code"] == "OUT_OF_STOCK"
    assert mandates.used == {} and holds(shop) == ["RELEASED"]
    assert place(250, key=key).json()["code"] == "OUT_OF_STOCK"  # gửi lại cùng khóa: cùng kết quả
    with shop.database.engine.begin() as c:
        c.execute(text("UPDATE stock SET on_hand = 5 WHERE variant_id = 'var_b'"))
    assert place(250).status_code == 201


@pytest.mark.parametrize("mode", [1, 2, 3])
def test_us_2_4_ac3_lower_modes_cannot_place_orders(shop, place, delegations, mode):
    """# US-2.4 AC3, US-2.6 AC1"""
    delegations.current = mode
    shop.add(headers=shop.auth())
    r = place()
    assert r.status_code == 403 and r.json()["code"] == "DELEGATION_MODE"


def test_only_agent_with_scope(shop, place):
    shop.add()
    assert place(headers=shop.auth()).status_code == 403
    assert place(headers=shop.agent("cart:write")).status_code == 403
    assert place(address={"line": "chỗ khác"}).status_code == 400  # agent không chọn được địa chỉ


def test_price_change_is_refused_before_asking_identity(shop, place, mandates):
    shop.add()
    assert place(900).json()["code"] == "PRICE_CHANGED"
    assert mandates.calls == [] and holds(shop) == []


def test_same_key_twice_places_one_order(shop, place):
    shop.add()
    key = str(uuid.uuid4())
    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(lambda _: place(key=key), range(4)))
    # Request tới muộn có thể thấy giỏ đã trống; gửi lại thì nhận đúng đơn cũ
    ids = {r.json()["order_id"] for r in replies if r.status_code == 201}
    assert len(ids) == 1 and {place(key=key).json()["order_id"]} == ids
    assert shop.event_names("order.").count("order.confirmed") == 1


def test_crash_between_authorize_and_order_is_recovered(shop, place, mandates):
    """identity đã trừ hạn mức nhưng cart-order không nhận được phản hồi, rồi không ai gửi lại."""
    shop.add()
    mandates.crash_after = True
    assert place().status_code == 503
    assert mandates.used and holds(shop) == ["PENDING"]
    assert run_job(shop) == 1
    assert mandates.used == {} and holds(shop) == ["RELEASED"]


def test_retry_after_lost_reply_places_the_same_order(shop, place, mandates):
    shop.add()
    key = str(uuid.uuid4())
    mandates.crash_after = True
    place(key=key)
    mandates.crash_after = False
    r = place(key=key)
    assert r.status_code == 201 and mandates.used == {OPEN: r.json()["order_id"]}
    assert run_job(shop) == 0 and mandates.used  # đơn đã có thì job không đụng tới


def test_late_retry_after_release_is_refused(shop, place, mandates):
    shop.add()
    key = str(uuid.uuid4())
    mandates.crash_after = True
    place(key=key)
    run_job(shop)
    mandates.crash_after = False
    assert place(key=key).json()["code"] == "REQUEST_EXPIRED"
    assert shop.events("order.") == []


def test_release_is_retried_when_identity_is_down(shop, place, mandates):
    shop.add()
    mandates.crash_after = True
    place()
    mandates.down = True
    assert run_job(shop) == 0 and holds(shop) == ["RELEASING"]
    mandates.down = False
    assert run_job(shop) == 1 and mandates.used == {}


def test_customer_can_cancel_agent_order(shop, place):
    """# US-2.7 AC2"""
    shop.add()
    order_id = place().json()["order_id"]
    assert shop.cancel(order_id).status_code == 200
    assert shop.order(order_id)["status"] == "CANCELLED" and shop.stock() == (10, 0)
