"""Ủy quyền, sổ địa chỉ, đồng ý — delegation-and-mandates, US-2.1, US-2.6, US-2.9."""

import pytest
from identity_testkit import bearer, make_token
from sqlalchemy import text

D = "/v1/users/me/delegations"
A = "/v1/users/me/addresses"
HOME = {"label": "Nhà", "full_name": "Nguyen Van A", "phone": "0901234567", "line": "12 Đường Số 1", "province": "Hà Nội"}


def user(sub="u-1"):
    return bearer(make_token(sub=sub))


def agent(sub="u-1", scope="delegation:read mandate:propose", azp="agent-buyer"):
    return bearer(make_token(sub=sub, azp=azp, scope=scope))


def service(azp="svc-cart-order"):
    return bearer(make_token(sub="svc", azp=azp))


def active_mode(client, sub="u-1"):
    r = client.get("/v1/delegations/active", params={"user": sub, "agent": "agent-buyer"}, headers=service())
    assert r.status_code == 200, r.text
    return r.json()["mode"]


def test_us_2_1_ac1_no_delegation_means_advise_only(client):
    assert active_mode(client) == 1
    assert client.get(D, headers=user()).json() == {"items": []}


def test_us_2_1_choosing_a_mode_replaces_the_old_one(client):
    first = client.post(D, json={"mode": 2}, headers=user()).json()
    second = client.post(D, json={"mode": 3}, headers=user())
    assert second.status_code == 201 and second.json()["agent"] == "agent-buyer"
    assert [d["id"] for d in client.get(D, headers=user()).json()["items"]] == [second.json()["id"]] != [first["id"]]
    assert active_mode(client) == 3
    assert active_mode(client, "u-2") == 1


@pytest.mark.parametrize("body", [
    {"mode": 5}, {"mode": 4}, {"mode": 4, "max_order_cents": 2500},
    {"mode": 4, "max_order_cents": 3000, "max_total_cents": 2500},
    {"mode": 4, "max_order_cents": 2500, "max_total_cents": 2500, "expires_in_hours": 24 * 8},
    {"mode": 2, "max_order_cents": 2500}, {"mode": 2, "user_id": "u-2"}, {"mode": 2, "agent": "agent-seller"},
])
def test_invalid_delegation_rejected(client, body):
    assert client.post(D, json=body, headers=user()).status_code == 400
    assert active_mode(client) == 1


def test_us_2_6_ac1_revoke_and_expiry_take_effect_immediately(client, session_factory):
    d = client.post(D, json={"mode": 3}, headers=user()).json()
    assert client.delete(f"{D}/{d['id']}", headers=user("u-2")).status_code == 404
    assert active_mode(client) == 3
    assert client.delete(f"{D}/{d['id']}", headers=user()).status_code == 204
    assert client.delete(f"{D}/{d['id']}", headers=user()).status_code == 204  # bấm hai lần
    assert active_mode(client) == 1

    client.post(D, json={"mode": 3}, headers=user())
    with session_factory.begin() as s:
        s.execute(text("UPDATE delegations SET expires_at = now() - interval '1 second'"))
    assert active_mode(client) == 1
    assert client.post(D, json={"mode": 2}, headers=user()).status_code == 201  # ủy quyền hết hạn không chặn cái mới


def test_agent_cannot_change_its_own_delegation(client):
    """A3: agent chỉ đọc được, và chỉ ủy quyền của chính nó."""
    d = client.post(D, json={"mode": 2}, headers=user()).json()
    assert client.post(D, json={"mode": 4, "max_order_cents": 1, "max_total_cents": 1}, headers=agent()).status_code == 403
    assert client.delete(f"{D}/{d['id']}", headers=agent()).status_code == 403
    assert len(client.get(D, headers=agent()).json()["items"]) == 1
    assert client.get(D, headers=agent(azp="agent-seller")).json()["items"] == []
    assert client.get(D, headers=agent(scope="cart:write")).json()["code"] == "SCOPE_REQUIRED"


@pytest.mark.parametrize("headers", [user(), agent(), service("svc-review")])
def test_active_lookup_only_for_cart_order(client, headers):
    r = client.get("/v1/delegations/active", params={"user": "u-1", "agent": "agent-buyer"}, headers=headers)
    assert r.status_code == 403


def test_address_book(client):
    first = client.post(A, json=HOME, headers=user())
    assert first.status_code == 201 and first.json()["is_default"] is True  # cái đầu tiên là mặc định
    office = client.post(A, json={**HOME, "label": "Công ty"}, headers=user()).json()
    assert office["is_default"] is False
    assert client.post(f"{A}/{office['id']}:make_default", headers=user()).json()["is_default"] is True
    assert client.post(f"{A}/{office['id']}:make_default", headers=user()).status_code == 200
    items = client.get(A, headers=user()).json()["items"]
    assert [(i["label"], i["is_default"]) for i in items] == [("Công ty", True), ("Nhà", False)]
    assert client.delete(f"{A}/{office['id']}", headers=user()).status_code == 204
    assert len(client.get(A, headers=user()).json()["items"]) == 1
    assert client.post(A, json={**HOME, "phone": "abc"}, headers=user()).status_code == 400


def test_address_is_private(client):
    """Agent và người khác không đọc được; chỉ cart-order lấy đúng địa chỉ của đúng khách."""
    a = client.post(A, json=HOME, headers=user()).json()
    assert client.get(A, headers=agent()).status_code == 403
    assert client.delete(f"{A}/{a['id']}", headers=user("u-2")).status_code == 404
    assert client.post(f"{A}/{a['id']}:make_default", headers=user("u-2")).status_code == 404
    path = f"/v1/internal/users/u-1/addresses/{a['id']}"
    assert client.get(path, headers=service()).json()["line"] == HOME["line"]
    assert client.get(path.replace("u-1", "u-2"), headers=service()).status_code == 404
    for headers in (user(), agent(), service("svc-review")):
        assert client.get(path, headers=headers).status_code == 403


def test_address_limit(client):
    for _ in range(10):
        assert client.post(A, json=HOME, headers=user()).status_code == 201
    assert client.post(A, json=HOME, headers=user()).json()["code"] == "TOO_MANY_ADDRESSES"


def test_us_2_9_ac2_agent_memory_needs_consent(client):
    url = "/v1/users/me/consents"
    assert client.get(url, headers=user()).json() == {"agent_memory": False}
    assert client.put(url, json={"purpose": "agent_memory", "granted": True}, headers=agent()).status_code == 403
    assert client.put(url, json={"purpose": "agent_memory", "granted": True}, headers=user()).json() == {"agent_memory": True}
    assert client.get(url, headers=agent()).json() == {"agent_memory": True}
    assert client.get(url, headers=user("u-2")).json() == {"agent_memory": False}
    assert client.put(url, json={"purpose": "agent_memory", "granted": False}, headers=user()).json() == {"agent_memory": False}
