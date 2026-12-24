import pytest
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError
from ecom_common.service import create_app
from fastapi.testclient import TestClient
from pydantic import BaseModel


class Address(BaseModel):
    phone: int


class Body(BaseModel):
    items: list[Address]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    # Không đặt TracerProvider toàn cục: test khác kiểm trường hợp chưa có tracing
    monkeypatch.setattr("ecom_common.service.setup_tracing", lambda *a, **k: None)
    app = create_app("demo", ready={"database": lambda: None})

    @app.get("/boom")
    def boom():
        raise ProblemError(409, "OUT_OF_STOCK", "hết", errors=[{"field": "x", "code": "Y"}])

    @app.post("/body")
    def body(_: Body):
        return {}

    return TestClient(app)


def test_problem_json(client):
    r = client.get("/boom")
    assert r.status_code == 409
    assert r.headers["content-type"] == "application/problem+json"
    assert r.json()["code"] == "OUT_OF_STOCK" and r.json()["errors"] == [{"field": "x", "code": "Y"}]
    assert r.json()["type"].endswith("/out-of-stock")


def test_validation_error_names_field_without_echoing_value(client):
    r = client.post("/body", json={"items": [{"phone": "so-bi-mat"}]})
    assert r.status_code == 400
    assert r.json()["errors"][0]["field"] == "items[0].phone"
    assert "so-bi-mat" not in r.text


def test_health_ready_metrics(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200

    def down():
        raise OSError

    client.app.state.ready_checks["database"] = down
    assert client.get("/ready").json() == {"status": "not_ready", "reason": "database"}
    assert client.get("/metrics").status_code == 200


def test_page_token_round_trip_and_rejects_garbage():
    assert decode_token(encode_token(12, "prd_1"), 2) == [12, "prd_1"]
    assert decode_token(None, 2) is None
    for bad in ("%%%", encode_token(1), "e30"):
        with pytest.raises(ProblemError):
            decode_token(bad, 2)
