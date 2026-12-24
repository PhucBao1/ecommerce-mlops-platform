"""Giỏ, đơn của tôi, quyền truy cập (US-1.6, US-1.11; THREAT_MODEL_checkout)."""

import uuid

from cart_order.load_stock import load
from ecom_common.testing import assert_openapi_committed

ANON = "ab" * 16
ADDRESS = {"full_name": "Lan Test", "phone": "0900000000", "line": "1 Đường Thử", "province": "Hà Nội"}


def test_cart_add_update_remove(shop):
    assert shop.add(quantity=2).json()["total_cents"] == 2000
    assert shop.add(quantity=1).json()["items"][0]["quantity"] == 3
    url = "/v1/carts/me/items/var_a"
    assert shop.client.patch(url, headers=shop.auth(), json={"quantity": 5}).json()["item_count"] == 5
    assert shop.client.delete(url, headers=shop.auth()).json()["items"] == []
    assert shop.client.patch(url, headers=shop.auth(), json={"quantity": 5}).status_code == 404
    assert shop.add("var_none").status_code == 404


def test_c4_quantity_limits(shop):
    for q in (0, -1, 11, 1.5, "3"):
        assert shop.add(quantity=q).status_code == 400
    shop.add(quantity=8)
    assert shop.add(quantity=3).json()["code"] == "MAX_QUANTITY"


def test_c1_c3_identity_and_price_cannot_be_sent(shop):
    h = shop.auth()
    assert shop.client.post("/v1/carts/me/items", headers=h, json={"variant_id": "var_a", "user_id": "u2"}).status_code == 400
    shop.add()
    for extra in ({"user_id": "u2"}, {"total_cents": 1}, {"items": []}):
        assert shop.checkout(1000, **extra).status_code == 400


def test_us_1_6_ac1_guest_cart_merges_once(shop):
    guest = {**shop.auth("svc", azp="svc-storefront", roles=()), "X-Anonymous-Id": ANON}
    shop.add("var_a", 2, headers=guest)
    shop.add("var_b", 1, headers=guest)
    shop.add("var_a", 1)
    merge = {**shop.auth(), "X-Anonymous-Id": ANON}
    for _ in range(2):
        cart = shop.client.post("/v1/carts/me:merge", headers=merge).json()
        assert {i["variant_id"]: i["quantity"] for i in cart["items"]} == {"var_a": 3, "var_b": 1}
    assert shop.client.get("/v1/carts/me", headers=guest).json()["items"] == []


def test_guest_cart_only_through_storefront(shop):
    assert shop.client.get("/v1/carts/me", headers={"X-Anonymous-Id": ANON}).status_code == 401
    other = shop.auth("svc", azp="svc-other", roles=())
    assert shop.client.get("/v1/carts/me", headers={**other, "X-Anonymous-Id": ANON}).status_code == 403
    bff = shop.auth("svc", azp="svc-storefront", roles=())
    assert shop.client.get("/v1/carts/me", headers=bff).status_code == 400
    assert shop.client.get("/v1/carts/me", headers={**bff, "X-Anonymous-Id": "1"}).status_code == 400
    # token của khách kèm X-Anonymous-Id vẫn chỉ thấy giỏ của chính mình
    shop.add(headers={**bff, "X-Anonymous-Id": ANON})
    assert shop.client.get("/v1/carts/me", headers={**shop.auth(), "X-Anonymous-Id": ANON}).json()["items"] == []


def test_c6_us_1_11_ac1_other_users_order_is_404(shop):
    order_id = shop.buy()
    assert shop.client.get(f"/v1/orders/{order_id}", headers=shop.auth("u2")).status_code == 404
    assert shop.cancel(order_id, user="u2").status_code == 404
    r = shop.client.post("/v1/carts/me:restore", headers=shop.auth("u2"), json={"order_id": order_id})
    assert r.status_code == 404
    assert shop.client.get("/v1/orders", headers=shop.auth("u2")).json()["items"] == []
    assert shop.order(order_id)["status"] == "AWAITING_PAYMENT"


def test_us_1_11_ac2_cancel_confirmed_order_refunds(shop):
    order_id = shop.buy()
    shop.pay(order_id)
    key = str(uuid.uuid4())
    r = shop.cancel(order_id, key=key)
    assert r.json()["status"] == "CANCELLED" and shop.stock() == (10, 0)
    assert shop.cancel(order_id, key=key).headers["idempotent-replayed"] == "true"
    assert shop.cancel(order_id).status_code == 200  # khóa mới, đơn đã hủy: không làm gì thêm
    assert shop.order(order_id)["refund_status"] == "DONE" and shop.payments.refunds == [order_id]


def test_cancel_when_already_paid_but_event_not_arrived(shop):
    order_id = shop.buy()
    event = shop.payment_event(order_id)
    shop.cancel(order_id)
    shop.deliver(event)
    order = shop.order(order_id)
    assert order["status"] == "CANCELLED" and order["refund_status"] == "DONE" and shop.payments.refunds == [order_id]


def test_orders_paging_and_isolation(shop):
    ids = []
    for _ in range(3):
        ids.append(shop.buy())
        shop.pay(ids[-1])
    first = shop.client.get("/v1/orders?page_size=2", headers=shop.auth()).json()
    second = shop.client.get("/v1/orders", params={"page_size": 2, "page_token": first["next_page_token"]},
                             headers=shop.auth()).json()
    assert [o["id"] for o in first["items"] + second["items"]] == ids[::-1] and second["next_page_token"] is None
    assert shop.client.get("/v1/orders?page_token=xyz", headers=shop.auth()).status_code == 400


def test_c5_c9_actor_recorded_and_roles_checked(shop):
    order_id = shop.buy()
    [placed] = shop.events("order.order.placed")
    assert placed["actor"]["type"] == "user" and placed["actor"]["id"] == "u1"
    assert shop.client.post(f"/v1/orders/{order_id}:ship", headers=shop.auth()).status_code == 403
    agent = shop.auth(azp="agent-buyer")
    assert shop.client.get("/v1/orders", headers=agent).status_code == 403


def test_address_never_leaves_the_orders_table(shop, caplog):
    order_id = shop.buy()
    shop.pay(order_id)
    text = str(shop.events()) + caplog.text
    for secret in ("Lan Test", "0900000000", "Đường Thử"):
        assert secret not in text
    r = shop.checkout(1000, address={"full_name": "X", "phone": "abc-bi-mat", "line": "", "province": "HN"})
    assert r.status_code == 400 and "abc-bi-mat" not in r.text
    assert {e["field"] for e in r.json()["errors"]} == {"address.full_name", "address.phone", "address.line"}


def test_us_1_12_order_items_only_for_review_service(shop):
    order_id = shop.buy()
    url = f"/v1/internal/orders/{order_id}/items"
    for who in ({}, {"azp": "svc-storefront"}, {"azp": "agent-buyer"}):
        assert shop.client.get(url, headers=shop.auth(**who)).status_code == 403
    review = shop.auth("svc", azp="svc-review", roles=())
    assert shop.client.get(url, headers=review).json() == {
        "order_id": order_id, "user_id": "u1", "status": "AWAITING_PAYMENT", "product_ids": ["prd_a"]}
    assert shop.client.get("/v1/internal/orders/ord_x/items", headers=review).status_code == 404


def test_checkout_requires_key(shop):
    shop.add()
    body = {"address": ADDRESS, "payment_method": "cod", "expected_total_cents": 1000}
    r = shop.client.post("/v1/checkout", headers=shop.auth(), json=body)
    assert r.status_code == 400 and r.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_public_stock(shop):
    r = shop.client.get("/v1/stock?variant_ids=var_a,var_x").json()["items"]
    assert r == [{"variant_id": "var_a", "availability": "IN_STOCK", "available": 10},
                 {"variant_id": "var_x", "availability": "OUT_OF_STOCK", "available": 0}]


def test_load_stock_keeps_existing(shop, tmp_path):
    path = tmp_path / "stock.csv"
    path.write_text("variant_id,on_hand\nvar_a,99\nvar_new,7\n")
    assert load(path) == 1 and load(path) == 0
    assert shop.stock() == (10, 0) and shop.stock("var_new") == (7, 0)
    [event] = shop.events("inventory.")
    assert event["payload"]["available"] == 7


def test_openapi_is_committed(client):
    assert client.get("/ready").status_code == 200
    assert_openapi_committed(client.app, "cart-order")
