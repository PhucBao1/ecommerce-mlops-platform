import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from payment_sim.settings import get_settings

    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    monkeypatch.setenv("SIM_SIGNING_SECRET", "chi-dung-trong-test-0123456789")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def database():
    from payment_sim.db import db
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini")
    db.engine = create_engine(url, pool_size=20)
    yield db
    db.engine.dispose()
    container.stop()


@pytest.fixture(scope="session")
def idp():
    return FakeIdP()


@pytest.fixture
def client(database, idp, monkeypatch):
    from fastapi.testclient import TestClient
    from payment_sim.main import app
    from payment_sim.providers import SimulatedProvider

    truncate_all(database.engine)
    idp.override(app, "payment-sim")
    client = TestClient(app, follow_redirects=False)
    # "Cổng" gọi IPN qua HTTP về chính service: trong test đi qua TestClient, vẫn đủ kiểm chữ ký
    monkeypatch.setattr(SimulatedProvider, "_send_ipn", staticmethod(
        lambda params: client.post("/v1/providers/simulated/ipn", json=params)))
    return client


@pytest.fixture
def chaos(monkeypatch):
    from payment_sim.settings import get_settings

    def _set(**env):
        for k, v in env.items():
            monkeypatch.setenv(k, str(v))
        get_settings.cache_clear()

    return _set


@pytest.fixture
def service(idp):
    return idp.headers("svc", "payment-sim", azp="svc-cart-order", roles=())


@pytest.fixture
def create(client, service):
    def _create(order="ord_00000001", amount=5000, key=None, **body):
        return client.post("/v1/payments", headers={**service, "Idempotency-Key": key or str(uuid.uuid4())},
                           json={"order_id": order, "user_id": "u1", "provider": "simulated", "amount_cents": amount,
                                 "return_url": "http://shop.localhost/orders/x", **body})

    return _create


@pytest.fixture
def emit(database, client):
    """Đưa event của cart-order qua đúng consumer idempotent."""
    from ecom_events.consumer import HANDLERS, EventProcessor
    from ecom_events.envelope import Actor, build_envelope
    from payment_sim import settlements  # noqa: F401  (đăng ký handler)

    def _emit(name, sellers, order="ord_00000001", envelope=None, discounts=()):
        items = [{"variant_id": f"v{i}", "product_id": f"p{i}", "category_id": None, "seller_id": s, "quantity": 1,
                  "unit_price_cents": cents, "discount_cents": dict(enumerate(discounts)).get(i, 0)} for i, (s, cents) in enumerate(sellers)]
        envelope = envelope or build_envelope(f"order.order.{name}.v1", {
            "order_id": order, "status": name.upper(), "total_cents": sum(c for _, c in sellers) - sum(discounts), "currency": "USD",
            "payment_method": "simulated", "reason": None, "items": items},
            producer="cart-order", actor=Actor(type="system", id="cart-order"), user_id="u1")
        topic = f"order.order.{name}.v1"
        [handler] = [h for h in HANDLERS if h.topic == topic]
        dlq = SimpleNamespace(produce=lambda *a, **k: pytest.fail(f"vào DLQ: {k}"), flush=lambda *_: 0)
        EventProcessor(handler, SimpleNamespace(decode=lambda *_: envelope), dlq, session_factory=database.factory,
                       backoff=()).process(topic, None, b"")
        return envelope

    return _emit


@pytest.fixture
def pay(client, create):
    def _pay(amount, order="ord_00000001"):
        payment = create(order, amount).json()
        client.post(f"/pay/{payment['id']}", data={"result": "success"})
        return payment

    return _pay


@pytest.fixture
def refund(client, service):
    return lambda payment, **body: client.post(f"/v1/payments/{payment['id']}:refund", json=body,
                                               headers={**service, "Idempotency-Key": str(uuid.uuid4())})
