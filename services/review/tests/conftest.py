from pathlib import Path

import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all


class FakeOrders:
    """Đơn theo mã, cùng hình dạng với `GET /v1/internal/orders/{id}/items` của cart-order."""

    def __init__(self):
        self.by_id = {"ord_1": {"order_id": "ord_1", "user_id": "u1", "status": "DELIVERED",
                                "product_ids": ["prd_a", "prd_b"]}}

    def get(self, order_id):
        return self.by_id.get(order_id)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from review.settings import get_settings

    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def database():
    from review.db import db
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini")
    db.engine = create_engine(url)
    yield db
    db.engine.dispose()
    container.stop()


@pytest.fixture(scope="session")
def idp():
    return FakeIdP()


@pytest.fixture
def orders():
    return FakeOrders()


@pytest.fixture
def client(database, idp, orders):
    from fastapi.testclient import TestClient
    from review.main import app
    from review.orders import get_orders

    truncate_all(database.engine)
    idp.override(app, "review")
    app.dependency_overrides[get_orders] = lambda: orders
    return TestClient(app)


@pytest.fixture
def write(client, idp):
    def _write(user="u1", *, order_id="ord_1", product_id="prd_a", rating=5, content="Hàng tốt", **auth):
        return client.post("/v1/reviews", headers=idp.headers(user, "review", **auth),
                           json={"order_id": order_id, "product_id": product_id, "rating": rating, "content": content})
    return _write
