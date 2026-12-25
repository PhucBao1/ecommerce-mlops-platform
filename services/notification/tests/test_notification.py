"""US-2.7, US-2.8: thông báo trong app, email, tùy chọn, SSE."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from ecom_common.testing import assert_openapi_committed
from ecom_events import registry
from ecom_events.envelope import Actor, build_envelope
from notification import mailer

AGENT = Actor(type="agent", id="agent-buyer", on_behalf_of="u1")
USER = Actor(type="user", id="u1")
API = "/v1/notifications"


def order(name="confirmed", actor=USER, user="u1", order_id="ord_abc123", **kw):
    payload = {"order_id": order_id, "status": name.upper(), "total_cents": 123456, "currency": "USD", "payment_method": "cod",
               "reason": kw.pop("reason", None),
               "items": [{"variant_id": "var_a", "product_id": "prd_a", "category_id": None, "seller_id": None,
                          "quantity": 2, "unit_price_cents": 61728}]}
    return build_envelope(f"order.order.{name}.v1", payload, producer="cart-order", actor=actor, user_id=user, **kw)


def proposed(connected: bool):
    return build_envelope("agent.action.proposed.v1", {
        "action_id": "act_1", "conversation_id": "cnv_1", "tool": "cancel_order", "mode": 2, "mandate_id": None,
        "args_summary": "{}", "user_connected": connected, "expires_at": datetime.now(timezone.utc),
    }, producer="agent", actor=AGENT, user_id="u1")


@pytest.fixture
def listing(client, as_user):
    return lambda user="u1": client.get(API, headers=as_user(user)).json()


@pytest.fixture
def mailbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "recipient", lambda user_id: f"{user_id}@example.test")
    monkeypatch.setattr(mailer, "send", lambda to, n: sent.append((to, n.title, n.body)))
    return sent


def test_us_2_7_ac1_agent_order_notifies_app_and_email(deliver, listing, mailbox):
    """# US-2.7 AC1"""
    deliver(order(actor=AGENT))
    out = listing()
    assert out["unread"] == 1
    item = out["items"][0]
    assert (item["type"], item["link"], item["order_id"]) == ("AGENT_ORDER_PLACED", "/orders/ord_abc123", "ord_abc123")
    assert "$1,234.56" in item["body"] and "2 món" in item["body"]
    assert mailer.send_due() == 1 and mailer.send_due() == 0
    assert mailbox == [("u1@example.test", "Trợ lý đã đặt đơn thay bạn", item["body"])]


def test_same_event_twice_notifies_once(deliver, listing, mailbox):
    event = order(actor=AGENT)
    assert [deliver(event), deliver(event)] == ["processed", "duplicate"]
    assert len(listing()["items"]) == 1
    assert mailer.send_due() == 1


def test_us_2_7_ac3_agent_order_cannot_be_turned_off(client, as_user, deliver, listing):
    """# US-2.7 AC3"""
    types = {p["type"] for p in client.get(f"{API}/preferences", headers=as_user()).json()["items"]}
    assert "AGENT_ORDER_PLACED" not in types and "ORDER_CONFIRMED" in types
    body = {"type": "AGENT_ORDER_PLACED", "channel": "app", "enabled": False}
    assert client.put(f"{API}/preferences", headers=as_user(), json=body).status_code == 400
    body = {"type": "ORDER_CONFIRMED", "channel": "app", "enabled": False}
    assert client.put(f"{API}/preferences", headers=as_user(), json=body).json()["code"] == "NOT_OPTIONAL"


def test_preferences_are_respected_per_user(client, as_user, deliver, listing, mailbox):
    for kind, channel in (("ORDER_CONFIRMED", "email"), ("ORDER_SHIPPED", "app")):
        r = client.put(f"{API}/preferences", headers=as_user(), json={"type": kind, "channel": channel, "enabled": False})
        assert r.status_code == 200
    for user in ("u1", "u2"):
        for name in ("confirmed", "shipped"):
            deliver(order(name, user=user))
    assert [i["type"] for i in listing("u1")["items"]] == ["ORDER_CONFIRMED"]
    assert [i["type"] for i in listing("u2")["items"]] == ["ORDER_SHIPPED", "ORDER_CONFIRMED"]
    mailer.send_due()
    assert [to for to, *_ in mailbox] == ["u2@example.test"]


def test_us_2_8_ac1_pending_action_only_when_chat_is_closed(deliver, listing):
    """# US-2.8 AC1"""
    deliver(proposed(connected=True))
    assert listing()["items"] == []
    deliver(proposed(connected=False))
    item = listing()["items"][0]
    assert (item["type"], item["link"]) == ("ACTION_PENDING", "/?assistant=cnv_1")
    assert "hủy đơn hàng" in item["body"]


@pytest.mark.parametrize("event", [
    order(user="sim-0001"), order(occurred_at=datetime.now(timezone.utc) - timedelta(days=2))], ids=["mô phỏng", "quá cũ"])
def test_simulated_and_old_events_are_ignored(deliver, database, event):
    assert deliver(event) == "processed"
    with database.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT count(*) FROM notifications").scalar() == 0


def test_cancelled_says_why(deliver, listing):
    deliver(order("cancelled", reason="EXPIRED"))
    assert "Quá hạn thanh toán" in listing()["items"][0]["body"]


def test_us_3_15_buyer_hears_about_each_return_decision(deliver, listing):
    payload = {"return_id": "ret_1", "order_id": "ord_abc123", "seller_id": "s-1", "kind": "RETURN", "reason": "defective",
               "refund_cents": 1999, "currency": "USD", "items": [{"variant_id": "v", "product_id": "p", "quantity": 1}]}
    for name in ("approved", "rejected", "refunded"):
        deliver(build_envelope(f"order.return.{name}.v1", payload, producer="cart-order", actor=USER, user_id="u1"))
    items = listing()["items"]
    assert {i["type"] for i in items} == {"RETURN_APPROVED", "RETURN_REJECTED", "RETURN_REFUNDED"}
    assert all("$19.99" in i["body"] and i["link"] == "/orders/ord_abc123#returns" for i in items)


def test_others_cannot_read_or_mark(client, as_user, deliver, listing):
    deliver(order())
    ntf = listing()["items"][0]["id"]
    assert listing("u2") == {"items": [], "unread": 0, "next_page_token": None}
    assert client.post(f"{API}/{ntf}:read", headers=as_user("u2")).status_code == 404
    assert client.get(API, headers=as_user(azp="agent-buyer")).status_code == 403
    assert client.post(f"{API}/{ntf}:read", headers=as_user()).status_code == 204
    assert listing()["unread"] == 0


def test_paging_and_read_all(client, as_user, deliver, listing):
    for n in range(3):
        deliver(order(order_id=f"ord_{n}"))
    first = client.get(API, headers=as_user(), params={"page_size": 2}).json()
    second = client.get(API, headers=as_user(), params={"page_size": 2, "page_token": first["next_page_token"]}).json()
    assert [i["order_id"] for i in first["items"] + second["items"]] == ["ord_2", "ord_1", "ord_0"]
    assert second["next_page_token"] is None
    assert client.post(f"{API}:read_all", headers=as_user()).status_code == 204
    assert listing()["unread"] == 0


def test_email_retries_three_times_then_fails(deliver, database, monkeypatch, caplog):
    def down(*_):
        raise ConnectionRefusedError("u1@example.test")
    monkeypatch.setattr(mailer, "recipient", lambda _: "u1@example.test")
    monkeypatch.setattr(mailer, "send", down)
    monkeypatch.setattr(mailer, "BACKOFF", (timedelta(0), timedelta(0)))
    deliver(order())
    assert mailer.send_due() == 3
    with database.engine.connect() as conn:
        row = conn.exec_driver_sql("SELECT status, attempts, last_error FROM email_deliveries").one()
    assert row == ("FAILED", 3, "ConnectionRefusedError")
    assert "example.test" not in caplog.text


def test_account_without_email_is_skipped(deliver, database, monkeypatch):
    fake = type("C", (), {"request": lambda *_, **__: httpx.Response(404)})()
    monkeypatch.setattr(mailer, "identity", lambda: fake)
    deliver(order())
    mailer.send_due()
    with database.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT status FROM email_deliveries").scalar() == "SKIPPED"


def test_stream_wakes_only_the_right_user(deliver, database, run_async):
    from notification.stream import Hub

    hub = Hub()

    async def scenario():
        mine, other = hub.subscribe("u1"), hub.subscribe("u2")
        hub.start()
        await mine.wait()  # đánh thức lúc vừa nối
        await other.wait()
        mine.clear(), other.clear()
        await asyncio.to_thread(deliver, order(actor=AGENT))
        await asyncio.wait_for(mine.wait(), 5)
        assert not other.is_set()

    try:
        run_async(scenario())
    finally:
        hub.stop()


def test_stream_endpoint_sends_unread_and_closes(client, as_user, deliver, monkeypatch):
    from notification.settings import get_settings

    monkeypatch.setattr(get_settings(), "stream_seconds", 0.2)
    deliver(order())
    r = client.get(f"{API}/stream", headers=as_user())
    assert r.headers["content-type"].startswith("text/event-stream")
    assert 'event: unread\ndata: {"unread": 1, "latest_id": "ntf_' in r.text
    monkeypatch.setattr(get_settings(), "max_streams_per_user", 0)
    assert client.get(f"{API}/stream", headers=as_user()).status_code == 429


def test_handlers_match_registered_schemas():
    from ecom_events.consumer import HANDLERS

    for h in HANDLERS:
        assert registry.parse_topic(h.topic)


def test_openapi_is_committed():
    from notification.main import app

    assert_openapi_committed(app, "notification")
