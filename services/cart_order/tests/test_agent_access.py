"""Agent dùng giỏ và đơn của khách (US-2.1 AC2, US-2.4 AC3, US-2.6; A2, A3)."""

import uuid

import pytest

ITEMS = "/v1/carts/me/items"


def keyed(headers, key=None):
    return {**headers, "Idempotency-Key": key or str(uuid.uuid4())}


def writes(shop, headers):
    """Mọi thao tác sửa giỏ, trả danh sách mã trạng thái."""
    c = shop.client
    return [c.post(ITEMS, headers=keyed(headers), json={"variant_id": "var_b"}).status_code,
            c.patch(f"{ITEMS}/var_a", headers=headers, json={"quantity": 5}).status_code,
            c.delete(f"{ITEMS}/var_a", headers=headers).status_code]


def cancel(shop, order_id, headers, key=None):
    return shop.client.post(f"/v1/orders/{order_id}:cancel", headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())})


def test_us_2_1_ac2_advise_mode_reads_but_never_writes(shop, delegations):
    shop.add()
    assert shop.client.get("/v1/carts/me", headers=shop.agent("cart:read")).json()["item_count"] == 1
    assert writes(shop, shop.agent("cart:write")) == [403] * 3
    assert shop.client.post(ITEMS, headers=shop.agent("cart:write"), json={"variant_id": "var_b"}).json()["code"] == "DELEGATION_MODE"
    assert shop.client.get("/v1/carts/me", headers=shop.auth()).json()["item_count"] == 1


def test_execute_mode_edits_the_customers_cart(shop, delegations):
    shop.add()
    delegations.current = 2
    assert writes(shop, shop.agent("cart:write")) == [200] * 3
    cart = shop.client.get("/v1/carts/me", headers=shop.auth()).json()
    assert [i["variant_id"] for i in cart["items"]] == ["var_b"]
    # khách khác không bị ảnh hưởng
    assert shop.client.get("/v1/carts/me", headers=shop.auth("u2")).json()["items"] == []


def test_a2_scope_is_required_even_in_a_high_mode(shop, delegations):
    delegations.current = 4
    order_id = shop.buy(method="cod")
    shop.add()
    assert writes(shop, shop.agent("cart:read", "order:read")) == [403] * 3
    for path in ("/v1/carts/me", "/v1/orders", f"/v1/orders/{order_id}"):
        assert shop.client.get(path, headers=shop.agent("cart:write")).json()["code"] == "SCOPE_REQUIRED"
    assert cancel(shop, order_id, shop.agent("order:read", "cart:write")).json()["code"] == "SCOPE_REQUIRED"


def test_agent_sees_orders_without_personal_data(shop):
    order_id = shop.buy()
    headers = shop.agent("order:read")
    assert [o["id"] for o in shop.client.get("/v1/orders", headers=headers).json()["items"]] == [order_id]
    order = shop.client.get(f"/v1/orders/{order_id}", headers=headers).json()
    assert order["status"] == "AWAITING_PAYMENT" and order["shipping"] is None and order["payment_redirect_url"] is None
    assert shop.order(order_id)["shipping"]["phone"] == "0900000000"
    assert shop.client.get(f"/v1/orders/{order_id}", headers=shop.agent("order:read", user="u2")).status_code == 404


def test_agent_cancels_only_when_allowed(shop, delegations):
    order_id = shop.buy(method="cod")
    headers = shop.agent("order:cancel")
    assert cancel(shop, order_id, headers).json()["code"] == "DELEGATION_MODE"
    delegations.current = 2
    assert cancel(shop, order_id, shop.agent("order:cancel", user="u2")).status_code == 404
    key = str(uuid.uuid4())
    first, again = cancel(shop, order_id, headers, key), cancel(shop, order_id, headers, key)
    assert first.json()["status"] == "CANCELLED" and again.json() == first.json()
    assert first.json()["shipping"] is None
    [event] = shop.events("order.order.cancelled")
    assert event["actor"] == {"type": "agent", "id": "agent-buyer", "on_behalf_of": "u1"}


def test_agent_cannot_replay_the_customers_answer(shop, delegations):
    delegations.current = 2
    order_id, key = shop.buy(method="cod"), str(uuid.uuid4())
    assert shop.cancel(order_id, key=key).json()["shipping"]
    assert cancel(shop, order_id, shop.agent("order:cancel"), key).json()["shipping"] is None


@pytest.mark.parametrize("mode", [1, 2, 3, 4])
def test_us_2_4_ac3_agent_cannot_check_out(shop, delegations, mode):
    """Chế độ 4 mở ở PR mandate-checkout, và chỉ khi có mandate."""
    delegations.current = mode
    shop.add()
    body = {"address": {"full_name": "Lan Test", "phone": "0900000000", "line": "1 Đường Thử", "province": "Hà Nội"},
            "payment_method": "cod", "expected_total_cents": 1000}
    headers = {**shop.agent("checkout:request", "cart:write"), "Idempotency-Key": str(uuid.uuid4())}
    assert shop.client.post("/v1/checkout", headers=headers, json=body).status_code == 403
    assert shop.client.get("/v1/orders", headers=shop.auth()).json()["items"] == []
    for path, data in (("me:merge", None), ("me:restore", {"order_id": "ord_1"})):
        assert shop.client.post(f"/v1/carts/{path}", headers=headers, json=data).status_code == 403


def test_service_accounts_have_no_orders(shop):
    assert shop.client.get("/v1/orders", headers=shop.auth("svc", azp="svc-review", roles=())).status_code == 403


def test_agent_add_is_idempotent(shop, delegations):
    """Agent gọi lại khi không rõ lần trước đã xong chưa: không cộng hai lần (US-2.3 AC1)."""
    delegations.current = 2
    headers, key = shop.agent("cart:write"), str(uuid.uuid4())
    body = {"variant_id": "var_a", "quantity": 2}
    for _ in range(3):
        assert shop.client.post(ITEMS, headers=keyed(headers, key), json=body).json()["item_count"] == 2
    assert shop.client.post(ITEMS, headers=keyed(headers, key), json={**body, "quantity": 3}).json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert shop.client.post(ITEMS, headers=headers, json=body).json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert shop.client.post(ITEMS, headers=keyed(headers), json=body).json()["item_count"] == 4
    assert shop.add().status_code == 200  # khách bấm trên trang không cần khóa


def test_us_2_4_ac2_price_change_after_cart_approval_needs_a_new_approval(shop, catalog, mandates):
    mandate_id = "mnd_" + "a" * 32
    shop.add()
    mandates.approved[mandate_id] = 1000
    catalog.prices["var_a"] = 1200
    r = shop.checkout(1200, mandate_id=mandate_id)  # khách đã thấy giá mới, nhưng giỏ duyệt là giá cũ
    assert (r.status_code, r.json()["code"]) == (409, "MANDATE_CART_CHANGED")
    mandates.approved[mandate_id] = 1200
    assert shop.checkout(1200, mandate_id=mandate_id).status_code == 201
