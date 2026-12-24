import uuid
from pathlib import Path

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
