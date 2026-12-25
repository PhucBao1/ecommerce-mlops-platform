"""Tồn kho, đơn và doanh số của người bán (US-3.4, US-3.7)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from cart_order import saga
from cart_order.models import Shipment
from cart_order.settings import OrderSettings
from conftest import ADDRESS


@pytest.fixture
def seller(client, shop):
    def _call(method, path, body=None, as_="s-1", key=None, **claims):
        headers = shop.auth("seller-user", **{"azp": "seller", "roles": ("seller",), "seller_id": as_, **claims})
        return client.request(method, f"/v1/seller{path}", json=body, headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())})

    return _call


@pytest.fixture
def adjust(seller):
    return lambda n, reason="restock", variant="var_a", **kw: seller(
        "POST", f"/stock/{variant}:adjust", {"quantity": n, "reason": reason}, **kw)


@pytest.fixture
def two_shops(shop, catalog):
    """Một đơn COD có hàng của s-1 (var_a × 2) và s-2 (var_b × 1)."""
    catalog.sellers["var_b"] = "s-2"
    shop.add("var_a", 2)
    shop.add("var_b", 1)
    return shop.checkout(2250, method="cod").json()["order_id"]


def test_us_3_4_ac1_restock_raises_stock_and_leaves_a_trace(adjust, seller, shop):
    assert adjust(20).json() == {"variant_id": "var_a", "on_hand": 30, "reserved": 0, "available": 30}
    [event] = shop.events("inventory.stock.adjusted")  # search dùng event này để đổi trạng thái còn hàng
    assert (event["payload"]["available"], event["payload"]["quantity"]) == (30, 20)
    [entry] = seller("GET", "/stock/adjustments").json()["items"]
    assert (entry["quantity"], entry["reason"], entry["on_hand_after"], entry["by_agent"]) == (20, "restock", 30, False)


def test_us_3_4_ac2_same_key_adds_once(adjust, shop):
    key = str(uuid.uuid4())
    with ThreadPoolExecutor(5) as pool:
        codes = {r.status_code for r in pool.map(lambda _: adjust(20, key=key), range(5))}
    assert codes == {200} and shop.stock() == (30, 0)
    assert adjust(21, key=key).json()["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_cannot_remove_stock_held_for_orders(adjust, shop):
    shop.buy(quantity=4)  # đang giữ 4
    assert adjust(-7, "correction").json()["code"] == "STOCK_BELOW_RESERVED"
    assert adjust(-6, "damaged").json()["available"] == 0


@pytest.mark.parametrize("n,reason", [(0, "correction"), (-1, "restock"), (1, "damaged"), (10_001, "restock"), (1, "gift"), (1.5, "restock")])
def test_bad_adjustments(adjust, n, reason):
    assert adjust(n, reason).status_code == 400


def test_new_product_starts_from_zero(adjust, seller, catalog):
    catalog.prices["var_new"] = 100
    assert seller("GET", "/stock?variant_ids=var_new").json()["items"][0]["on_hand"] == 0
    assert adjust(-1, "correction", "var_new").status_code == 409
    assert adjust(5, variant="var_new").json()["available"] == 5


def test_stock_of_another_shop_is_off_limits(adjust, seller, catalog, shop):
    catalog.sellers["var_b"] = "s-2"
    assert adjust(5, variant="var_b").status_code == 404 and shop.stock("var_b") == (10, 0)
    assert [i["variant_id"] for i in seller("GET", "/stock?variant_ids=var_a,var_b,var_x").json()["items"]] == ["var_a"]
    assert seller("GET", "/stock/adjustments", as_="s-2").json()["items"] == []


def test_us_3_7_ac1_only_orders_with_my_products_and_only_my_part(two_shops, seller, shop):
    mine = shop.buy(user="u2", method="cod")  # chỉ có hàng của s-1
    shop.buy(user="u3")  # chưa trả tiền: chưa tới việc của shop
    assert [o["id"] for o in seller("GET", "/orders").json()["items"]] == [mine, two_shops]
    [order] = seller("GET", "/orders", as_="s-2").json()["items"]
    assert (order["id"], order["amount_cents"], [i["variant_id"] for i in order["items"]]) == (two_shops, 250, ["var_b"])
    assert seller("GET", f"/orders/{mine}", as_="s-2").status_code == 404
    assert seller("POST", f"/orders/{mine}:ship", as_="s-2").status_code == 404
    page = seller("GET", "/orders?page_size=1").json()
    assert [o["id"] for o in seller("GET", f"/orders?page_size=1&page_token={page['next_page_token']}").json()["items"]] == [two_shops]


def test_us_3_7_ac2_order_ships_when_every_shop_has_sent(two_shops, seller, shop):
    first = seller("POST", f"/orders/{two_shops}:ship").json()
    assert first["shipped_at"] and first["other_shops"] and not first["can_ship"] and first["status"] == "CONFIRMED"
    # Hàng đã đi một phần: khách không hủy lấy lại tiền được nữa
    assert not shop.order(two_shops)["cancellable"]
    assert shop.cancel(two_shops).json()["code"] == "NOT_CANCELLABLE"
    assert seller("POST", f"/orders/{two_shops}:ship", as_="s-2").json()["status"] == "SHIPPED"
    assert seller("POST", f"/orders/{two_shops}:ship").json()["status"] == "SHIPPED"  # bấm lại
    assert len(shop.events("order.order.shipped")) == 1  # notification báo cho khách từ event này


def test_us_3_7_ac3_seller_sees_only_what_delivery_needs(two_shops, seller):
    order = seller("GET", f"/orders/{two_shops}")
    assert order.json()["shipping"] == {k: ADDRESS[k] for k in ("full_name", "line", "province")}
    assert ADDRESS["phone"] not in order.text and "u1" not in order.text
    agent = seller("GET", f"/orders/{two_shops}", azp="agent-seller", scope="order:read")
    assert agent.json()["shipping"] is None


def test_cancelled_order_cannot_be_shipped(shop, seller):
    order_id = shop.buy(method="cod")
    shop.cancel(order_id)
    assert seller("POST", f"/orders/{order_id}:ship").json()["code"] == "NOT_SHIPPABLE"
    assert seller("GET", "/orders?to_ship=true").json()["items"] == []


def test_auto_shipping_leaves_real_shops_alone(two_shops, shop, seller, monkeypatch):
    simulated = shop.buy(user="sim-0001", method="cod")
    monkeypatch.setattr(saga, "get_settings", lambda: OrderSettings(auto_ship_seconds=60, manual_ship_sellers="s-1,s-9"))
    with shop.database.factory() as s, s.begin():
        s.query(Shipment).update({"created_at": datetime(2020, 1, 1, tzinfo=timezone.utc)})
    saga.simulate_shipping()
    assert seller("GET", f"/orders/{two_shops}", as_="s-2").json()["shipped_at"]
    assert seller("GET", f"/orders/{two_shops}").json()["can_ship"]
    assert shop.order(simulated, user="sim-0001")["status"] == "SHIPPED"


def test_sales_count_only_my_items_and_skip_cancelled(two_shops, shop, seller):
    assert shop.cancel(shop.buy(user="u2", method="cod"), user="u2").status_code == 200
    sales = seller("GET", "/sales?days=7").json()
    assert (sales["orders"], sales["units"], sales["revenue_cents"], sales["to_ship"]) == (1, 2, 2000, 1)
    assert len(sales["by_day"]) == 7 and sales["by_day"][-1]["units"] == 2
    assert [(p["variant_id"], p["units"]) for p in sales["by_product"]] == [("var_a", 2)]


def test_who_may_call(seller, adjust):
    for claims in ({"roles": ("buyer",)}, {"as_": None}, {"azp": "agent-seller", "scope": "catalog:read"}):
        for path in ("/orders", "/sales", "/stock?variant_ids=var_a", "/stock/adjustments"):
            assert seller("GET", path, **claims).status_code == 403, (path, claims)
        assert adjust(1, **claims).status_code == 403
        assert seller("POST", "/orders/ord_x:ship", **claims).status_code == 403
    assert adjust(1, azp="agent-seller", scope="seller:inventory:write").status_code == 200
    assert seller("POST", "/orders/ord_x:ship", azp="agent-seller", scope="order:read").json()["code"] == "USER_TOKEN_REQUIRED"
