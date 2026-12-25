"""payment-sim (US-1.9, US-1.10; THREAT_MODEL_checkout C2, C8; design doc payment-sim)."""

import uuid

from ecom_common.testing import assert_openapi_committed
from ecom_events import registry
from ecom_events.outbox import OutboxEvent
from payment_sim.models import GatewayRecord, Payment, PaymentCallback
from payment_sim.providers import sign
from payment_sim.reconcile import reconcile
from payment_sim.settings import get_settings
from sqlalchemy import select

CLEAN = {"unbalanced": [], "gateway_vs_payments": [], "charge_vs_payments": [], "order_vs_payments": [], "gateway_vs_payouts": [], "gateway_balance": []}


def events(database):
    with database.factory() as s:
        return [registry.decode(e.topic, e.payload_avro)["event_type"]
                for e in s.scalars(select(OutboxEvent).order_by(OutboxEvent.id))]


def row(database, payment_id):
    with database.factory() as s:
        return s.get(Payment, payment_id)


def pay(client, payment, result="success"):
    return client.post(f"/pay/{payment['id']}", data={"result": result})


def test_pay_success_goes_through_signed_ipn(client, create, database):
    p = create().json()
    assert p["status"] == "CREATED" and p["redirect_url"].endswith(p["id"])
    r = pay(client, p)
    assert r.status_code == 303 and r.headers["location"] == "http://shop.localhost/orders/x"
    assert row(database, p["id"]).status == "SUCCEEDED"
    assert events(database) == ["payment.payment.succeeded"]
    with database.factory() as s:
        [callback] = s.scalars(select(PaymentCallback)).all()
    assert callback.signature_ok and callback.outcome == "applied"


def test_us_1_10_ac1_failure_and_cancel_button(client, create, database):
    for order, button in (("ord_0000000a", "fail"), ("ord_0000000b", "cancel")):
        p = create(order).json()
        pay(client, p, button)
        assert row(database, p["id"]).status == "FAILED"
    assert events(database) == ["payment.payment.failed"] * 2


def test_us_1_10_ac3_page_says_it_is_a_test(client, create):
    page = client.get(f"/pay/{create().json()['id']}")
    assert "Môi trường thử nghiệm — không trừ tiền thật" in page.text and "$50.00" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]


def test_us_1_9_same_order_is_one_payment(client, create, database):
    key = str(uuid.uuid4())
    first, replay = create(key=key), create(key=key)
    other_key = create()
    assert first.json() == replay.json() == other_key.json()
    assert replay.headers["idempotent-replayed"] == "true"
    assert create(key=key, amount=1).json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert create(amount=1).json()["code"] == "PAYMENT_MISMATCH"


def test_us_1_9_ac2_duplicate_ipn_applies_once(client, create, database, chaos):
    chaos(SIM_DUPLICATE_IPN_RATE=1)
    p = create().json()
    pay(client, p)
    pay(client, p)  # bấm lại trang đã trả
    assert events(database) == ["payment.payment.succeeded"]
    with database.factory() as s:
        assert {c.outcome for c in s.scalars(select(PaymentCallback))} == {"applied", "duplicate"}


def test_c2_forged_callbacks_are_rejected(client, create, database):
    p = create().json()
    ref = row(database, p["id"]).provider_ref
    good = {"provider_ref": ref, "amount_cents": 5000, "status": "SUCCEEDED"}
    secret = get_settings().sim_signing_secret
    ipn = "/v1/providers/simulated/ipn"
    assert client.post(ipn, json=good).status_code == 400  # thiếu chữ ký
    assert client.post(ipn, json={**good, "signature": sign(good, "sai-secret")}).status_code == 400
    cheap = {**good, "amount_cents": 1}
    assert client.post(ipn, json={**cheap, "signature": sign(cheap, secret)}).json()["outcome"] == "amount_mismatch"
    ghost = {**good, "provider_ref": "sim_khong_co"}
    assert client.post(ipn, json={**ghost, "signature": sign(ghost, secret)}).status_code == 404
    assert row(database, p["id"]).status == "CREATED" and events(database) == []


def test_us_1_10_ac2_lost_ipn_is_recovered_by_cancel(client, create, database, chaos, service):
    """Khách đã trả nhưng IPN mất: hỏi lại cổng thì ra SUCCEEDED, không bị hủy."""
    chaos(SIM_DROP_IPN_RATE=1)
    p = create().json()
    pay(client, p)
    assert row(database, p["id"]).status == "CREATED"
    r = client.post(f"/v1/payments/by-order/{p['order_id']}:cancel", headers=service)
    assert r.json()["status"] == "SUCCEEDED" and events(database) == ["payment.payment.succeeded"]


def test_cancel_closes_the_gateway_so_late_pay_does_nothing(client, create, database, service):
    p = create().json()
    url = f"/v1/payments/by-order/{p['order_id']}:cancel"
    assert client.post(url, headers=service).json()["status"] == "CANCELLED"
    assert client.post(url, headers=service).json()["status"] == "CANCELLED"
    pay(client, p)
    assert row(database, p["id"]).status == "CANCELLED" and events(database) == []


def test_late_success_after_cancel_is_refunded(client, create, database, service):
    """Cổng thật có thể báo thành công sau khi ta đã hủy → trả tiền, không hồi sinh đơn."""
    p = create().json()
    client.post(f"/v1/payments/by-order/{p['order_id']}:cancel", headers=service)
    ref = row(database, p["id"]).provider_ref
    with database.factory() as s, s.begin():
        s.get(GatewayRecord, ref).status = "SUCCEEDED"
    params = {"provider_ref": ref, "amount_cents": 5000, "status": "SUCCEEDED"}
    params["signature"] = sign(params, get_settings().sim_signing_secret)
    assert client.post("/v1/providers/simulated/ipn", json=params).json()["outcome"] == "late_refunded"
    assert row(database, p["id"]).status == "REFUNDED" and events(database) == ["payment.refund.succeeded"]
    assert reconcile() == CLEAN


def test_refund_once(client, create, database, service):
    p = create().json()
    url = f"/v1/payments/{p['id']}:refund"
    key = {"Idempotency-Key": str(uuid.uuid4())}
    assert client.post(url, headers={**service, "Idempotency-Key": str(uuid.uuid4())}).json()["code"] == "NOT_REFUNDABLE"
    pay(client, p)
    assert client.post(url, headers={**service, **key}).json()["status"] == "REFUNDED"
    assert client.post(url, headers={**service, **key}).json()["status"] == "REFUNDED"


def test_fail_rate_and_cod(client, create, database, chaos):
    chaos(SIM_FAIL_RATE=1)
    p = create("ord_0000000c").json()
    pay(client, p)
    assert row(database, p["id"]).status == "FAILED"
    cod = create("ord_0000000d", provider="cod").json()
    assert cod["status"] == "SUCCEEDED" and cod["redirect_url"] is None


def test_only_cart_order_may_call(client, idp, create):
    body = {"order_id": "ord_00000001", "user_id": "u1", "provider": "simulated", "amount_cents": 1}
    key = {"Idempotency-Key": str(uuid.uuid4())}
    assert client.post("/v1/payments", json=body, headers=key).status_code == 401
    for who in ({"azp": "storefront"}, {"azp": "svc-storefront"}, {"azp": "agent-buyer"}):
        assert client.post("/v1/payments", json=body,
                           headers={**idp.headers("u1", "payment-sim", **who), **key}).status_code == 403
    assert create(return_url="https://evil.example/").json()["code"] == "INVALID_RETURN_URL"


def test_openapi_is_committed(client):
    assert client.get("/ready").status_code == 200
    assert_openapi_committed(client.app, "payment-sim")
