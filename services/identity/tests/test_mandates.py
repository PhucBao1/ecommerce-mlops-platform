"""Mandate — delegation-and-mandates mục 4, US-2.4, US-2.5, US-2.6; mối đe dọa A2, A3, A4."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from identity_testkit import bearer, make_token
from sqlalchemy import text
from test_delegations import HOME, A, D, agent, service, user

ITEM = {"variant_id": "var_1", "product_id": "prd_1", "title": "Water filter", "unit_price_cents": 1000, "quantity": 2,
        "category_ids": ["cat_root", "cat_filter"]}


def delegate(client, mode=4, sub="u-1", order=2500, total=5000):
    limits = {"max_order_cents": order, "max_total_cents": total} if mode == 4 else {}
    r = client.post(D, json={"mode": mode, **limits}, headers=user(sub))
    assert r.status_code == 201, r.text
    return r.json()


def open_mandate(client, sub="u-1", approve=True, **constraints):
    address = client.post(A, json=HOME, headers=user(sub)).json()["id"]
    body = {"max_order_cents": 2500, "max_total_cents": 5000, "ship_to_address_id": address, **constraints}
    r = client.post("/v1/mandates/open", json={"constraints": body}, headers=user(sub))
    assert r.status_code == 201, r.text
    if approve:
        r = client.post(f"/v1/mandates/{r.json()['id']}:approve", headers=user(sub))
        assert r.json()["status"] == "APPROVED"
    return r.json()


def authorize(client, m, order_id="ord_1", *, item=None, sub="u-1", **changes):
    body = {"order_id": order_id, "user_id": sub, "agent": "agent-buyer", "items": [{**ITEM, **(item or {})}],
            "payment_method": "cod", "ship_to_address_id": m["constraints"]["ship_to_address_id"], **changes}
    return client.post(f"/v1/mandates/{m['id']}:authorize", json=body, headers=service())


def release(client, order_id="ord_1"):
    return client.post(f"/v1/mandates/by-order/{order_id}:release", json={"user_id": "u-1", "reason": "OUT_OF_STOCK"}, headers=service())


def mandates(client, sub="u-1"):
    return {m["id"]: m for m in client.get("/v1/users/me/mandates", headers=user(sub)).json()["items"]}


def spent(client):
    return client.get(D, headers=user()).json()["items"][0]["spent_cents"]


def propose(client, items=(ITEM,)):
    return client.post("/v1/mandates/cart", json={"items": list(items)}, headers=agent())


def test_us_2_4_ac1_cart_mandate_approved_by_the_user(client):
    delegate(client, 3)
    m = propose(client)
    assert m.status_code == 201, m.text
    m = m.json()
    assert (m["kind"], m["status"], m["total_cents"]) == ("closed", "PENDING_APPROVAL", 2000)
    for _ in range(2):  # bấm hai lần
        assert client.post(f"/v1/mandates/{m['id']}:approve", headers=user()).json()["status"] == "APPROVED"
    # đề xuất mới thay cái cũ
    second = propose(client, [{**ITEM, "quantity": 1}]).json()
    assert mandates(client)[m["id"]]["status"] == "REVOKED"
    assert client.post(f"/v1/mandates/{second['id']}:reject", headers=user()).json()["status"] == "REJECTED"
    assert client.post(f"/v1/mandates/{second['id']}:approve", headers=user()).json()["code"] == "MANDATE_NOT_PENDING"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_a3_only_the_owner_decides(client, action):
    delegate(client, 3)
    m = propose(client).json()
    url = f"/v1/mandates/{m['id']}:{action}"
    assert client.post(url, headers=agent()).status_code == 403
    assert client.post(url, headers=service()).status_code == 403
    assert client.post(url, headers=user("u-2")).status_code == 404
    assert mandates(client)[m["id"]]["status"] == "PENDING_APPROVAL"


def test_modes_limit_what_can_be_proposed(client):
    assert propose(client).json()["code"] == "DELEGATION_MODE"
    delegate(client, 2)
    assert propose(client).json()["code"] == "DELEGATION_MODE"
    address = client.post(A, json=HOME, headers=user()).json()["id"]
    c = {"max_order_cents": 1, "max_total_cents": 1, "ship_to_address_id": address}
    assert client.post("/v1/mandates/open", json={"constraints": c}, headers=user()).status_code == 403
    delegate(client, 4)
    assert client.post("/v1/mandates/open", json={"constraints": c}, headers=agent()).status_code == 403
    assert client.post("/v1/mandates/cart", json={"items": [ITEM]}, headers=user()).status_code == 403
    # địa chỉ của người khác
    delegate(client, 4, "u-2")
    assert client.post("/v1/mandates/open", json={"constraints": c}, headers=user("u-2")).status_code == 404


def test_us_2_5_ac1_order_gets_its_own_closed_mandate(client):
    delegate(client)
    m = open_mandate(client, category_ids=["cat_filter"])
    r = authorize(client, m)
    assert r.status_code == 200, r.text
    again = authorize(client, m)  # cart-order gọi lại vì mất phản hồi
    assert again.json() == r.json() and spent(client) == 2000
    rows = mandates(client)
    closed = rows[r.json()["mandate_id"]]
    assert (closed["kind"], closed["parent_id"], closed["order_id"], closed["total_cents"]) == ("closed", m["id"], "ord_1", 2000)
    assert rows[m["id"]]["status"] == "USED"


@pytest.mark.parametrize("constraints, item, changes, reason", [
    ({}, {"quantity": 3}, {}, "ORDER_LIMIT"),
    ({"max_total_cents": 1500, "max_order_cents": 2500}, {}, {}, "TOTAL_LIMIT"),
    ({"category_ids": ["cat_other"]}, {}, {}, "CATEGORY"),
    ({"product_ids": ["prd_9"]}, {}, {}, "PRODUCT"),
    ({}, {}, {"payment_method": "simulated"}, "PAYMENT_METHOD"),
    ({}, {}, {"ship_to_address_id": "adr_other"}, "ADDRESS"),
])
def test_us_2_5_ac2_violation_is_refused_with_a_reason(client, constraints, item, changes, reason):
    delegate(client)
    m = open_mandate(client, **constraints)
    r = authorize(client, m, item=item, **changes)
    assert r.status_code == 403 and r.json()["code"] == "MANDATE_VIOLATED"
    assert [e["code"] for e in r.json()["errors"]] == [reason]
    assert spent(client) == 0 and mandates(client)[m["id"]]["status"] == "APPROVED"


def test_us_2_5_ac3_used_mandate_refuses_a_second_order(client):
    delegate(client)
    m = open_mandate(client)
    assert authorize(client, m).status_code == 200
    r = authorize(client, m, "ord_2")
    assert r.status_code == 403 and r.json()["code"] == "MANDATE_USED"


def test_us_2_5_ac4_released_mandate_is_usable_again(client):
    delegate(client)
    m = open_mandate(client)
    assert authorize(client, m).status_code == 200
    for _ in range(2):
        assert release(client).status_code == 204
    assert spent(client) == 0 and mandates(client)[m["id"]]["status"] == "APPROVED"
    assert authorize(client, m).json()["code"] == "ORDER_ALREADY_DECIDED"  # đơn đã hủy không sống lại
    assert authorize(client, m, "ord_2").status_code == 200


def test_release_before_authorize_blocks_the_late_request(client):
    delegate(client)
    m = open_mandate(client)
    assert release(client).status_code == 204
    assert authorize(client, m).status_code == 409
    assert spent(client) == 0


def test_parallel_orders_cannot_share_one_mandate(client):
    delegate(client)
    m = open_mandate(client)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda i: authorize(client, m, f"ord_{i}").status_code, range(8)))
    assert sorted(codes) == [200] + [403] * 7
    assert spent(client) == 2000


def test_parallel_mandates_cannot_exceed_the_delegation_total(client):
    delegate(client, total=3000)
    rows = [open_mandate(client) for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda i: authorize(client, rows[i], f"ord_{i}").status_code, range(4)))
    assert sorted(codes) == [200] + [403] * 3
    assert spent(client) == 2000


def test_us_2_6_ac2_revoking_delegation_revokes_its_mandates(client):
    d = delegate(client)
    approved, pending = open_mandate(client), open_mandate(client, approve=False)
    client.delete(f"{D}/{d['id']}", headers=user())
    rows = mandates(client)
    assert {rows[m["id"]]["status"] for m in (approved, pending)} == {"REVOKED"}
    assert authorize(client, approved).json()["code"] == "MANDATE_NOT_ACTIVE"
    assert client.post(f"/v1/mandates/{pending['id']}:approve", headers=user()).status_code == 409


def test_release_after_revoke_does_not_revive_the_mandate(client):
    d = delegate(client)
    m = open_mandate(client)
    authorize(client, m)
    client.delete(f"{D}/{d['id']}", headers=user())
    assert release(client).status_code == 204
    assert mandates(client)[m["id"]]["status"] == "REVOKED"


def test_unapproved_revoked_and_expired_mandates_are_refused(client, session_factory):
    delegate(client)
    assert authorize(client, open_mandate(client, approve=False)).status_code == 403
    m = open_mandate(client)
    assert client.delete(f"/v1/users/me/mandates/{m['id']}", headers=agent()).status_code == 403
    assert client.delete(f"/v1/users/me/mandates/{m['id']}", headers=user()).status_code == 204
    assert authorize(client, m, "ord_2").status_code == 403
    m = open_mandate(client)
    with session_factory.begin() as s:
        s.execute(text("UPDATE mandates SET expires_at = now() - interval '1 second'"))
    assert mandates(client)[m["id"]]["status"] == "EXPIRED"
    assert authorize(client, m, "ord_3").json()["code"] == "MANDATE_NOT_ACTIVE"


def test_a4_mandate_edited_in_the_database_is_refused(client, session_factory):
    delegate(client)
    m = open_mandate(client)
    with session_factory.begin() as s:
        s.execute(text("UPDATE mandates SET constraints = jsonb_set(constraints, '{max_order_cents}', '99999')"))
    assert authorize(client, m).json()["code"] == "MANDATE_TAMPERED"


def test_authorize_checks_owner_agent_and_caller(client):
    delegate(client)
    m = open_mandate(client)
    assert authorize(client, m, sub="u-2").status_code == 404
    assert authorize(client, m, agent="agent-seller").status_code == 403
    body = {"order_id": "ord_1", "user_id": "u-1", "agent": "agent-buyer", "items": [ITEM], "payment_method": "cod",
            "ship_to_address_id": "adr_1"}
    for headers in (user(), agent(), service("svc-review"), bearer(make_token(azp="svc-cart-order", aud="cart-order"))):
        assert client.post(f"/v1/mandates/{m['id']}:authorize", json=body, headers=headers).status_code in (401, 403)
        assert client.post("/v1/mandates/by-order/ord_1:release", json={"user_id": "u-1", "reason": "X"}, headers=headers).status_code in (401, 403)


def test_every_change_is_logged(client, session_factory):
    delegate(client)
    m = open_mandate(client)
    authorize(client, m)
    release(client)
    with session_factory() as s:
        log = s.execute(text("SELECT status, actor FROM mandate_events WHERE mandate_id = :id ORDER BY id"), {"id": m["id"]}).all()
    assert log == [("PENDING_APPROVAL", "u-1"), ("APPROVED", "u-1"), ("USED", "agent-buyer"), ("APPROVED", "svc-cart-order")]


def test_us_2_4_ac2_customer_checkout_must_match_the_approved_cart(client):
    delegate(client, 3)
    m = propose(client).json()

    def verify(item=ITEM, **kw):
        r = client.post(f"/v1/mandates/{m['id']}:verify-cart", json={"user_id": "u-1", "items": [item], **kw}, headers=service())
        return r.json()["code"] if r.content else r.status_code

    assert verify() == "MANDATE_NOT_ACTIVE"  # chưa duyệt
    client.post(f"/v1/mandates/{m['id']}:approve", headers=user())
    assert verify() == 204
    assert verify({**ITEM, "unit_price_cents": 1100}) == "MANDATE_CART_CHANGED"
    assert verify({**ITEM, "quantity": 3}) == "MANDATE_CART_CHANGED"
    assert verify(user_id="u-2") == "NOT_FOUND"
    for headers in (user(), agent()):
        r = client.post(f"/v1/mandates/{m['id']}:verify-cart", json={"user_id": "u-1", "items": [ITEM]}, headers=headers)
        assert r.status_code == 403
