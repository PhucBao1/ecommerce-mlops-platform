"""Artifact nhỏ dựng tay: 12 sản phẩm, hai nhóm sở thích tách hẳn nhau (0–5 và 6–11)."""

import json
from pathlib import Path

import numpy as np
import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all

N = 12


def write_model(directory: Path) -> Path:
    vectors = np.zeros((N, 4), np.float32)
    vectors[:6, 0], vectors[6:, 1] = 1, 1
    vectors[:, 2] = np.linspace(0, 0.2, N)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    similar = np.full((N, 5), -1, np.int32)
    similar[0] = [1, 2, 3, 4, 5]
    complement, value = np.full((N, 3), -1, np.int32), np.zeros((N, 3), np.float32)
    complement[0], value[0] = [6, 7, -1], [0.5, 0.4, 0]
    complement[1], value[1] = [7, 0, -1], [0.3, 0.2, 0]
    np.savez(directory / "model.npz", item_vectors=vectors, popularity=np.zeros(N, np.float32),
             recency=np.linspace(0.5, -0.5, 20, dtype=np.float32), w1=np.zeros((8, 4), np.float32),
             b1=np.zeros(8, np.float32), w2=np.zeros((4, 8), np.float32), b2=np.zeros(4, np.float32),
             similar=similar, complement=complement, complement_score=value,
             trending=np.arange(N, dtype=np.float32), leaf=np.arange(N) // 3,
             branch=np.arange(N) // 6)
    (directory / "items.json").write_text(json.dumps([f"prd_{i}" for i in range(N)]))
    (directory / "metadata.json").write_text(json.dumps({"model_version": "test-1"}))
    return directory


@pytest.fixture(scope="session")
def model_dir(tmp_path_factory):
    return write_model(tmp_path_factory.mktemp("model"))


@pytest.fixture(autouse=True)
def _env(monkeypatch, model_dir):
    from recommendation.engine import get_engine
    from recommendation.settings import get_settings

    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    monkeypatch.setenv("MODEL_DIR", str(model_dir))
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture(scope="session")
def database():
    from recommendation.db import db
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
def sent(monkeypatch):
    from recommendation import events

    class Producer:
        messages = []

        def send(self, envelope, key):
            from ecom_events import registry

            registry.encode(envelope)  # đúng schema
            self.messages.append(envelope)

    producer = Producer()
    producer.messages = []
    monkeypatch.setattr(events, "get_producer", lambda: producer)
    return producer.messages


@pytest.fixture
def client(database, idp, sent):
    from fastapi.testclient import TestClient
    from recommendation.main import app

    truncate_all(database.engine)
    idp.override(app, "recommendation")
    return TestClient(app)


@pytest.fixture
def emit(client, database):
    """Đưa event qua đúng consumer idempotent của ecom_events."""
    from types import SimpleNamespace

    from ecom_events.consumer import HANDLERS, EventProcessor
    from ecom_events.envelope import Actor, build_envelope
    from recommendation import consumers  # noqa: F401

    def _emit(topic, payload, *, user="u1", session="sid-12345678", **kw):
        envelope = build_envelope(topic, payload, producer="test", user_id=user, session_id=session,
                                  actor=Actor(type="user", id=user or "anonymous"), **kw)
        [handler] = [h for h in HANDLERS if h.topic == topic]
        return EventProcessor(handler, SimpleNamespace(decode=lambda *_: envelope), None,
                              session_factory=database.factory, backoff=()).process(topic, None, b"")

    for i in range(N):
        _emit("catalog.product.upserted.v1", {"product_id": f"prd_{i}", "variant_id": f"var_{i}", "title": f"Product {i}",
                                              "status": "ACTIVE", "version": 1})
    return _emit


@pytest.fixture
def recommend(client, idp):
    def _recommend(slot="home.for_you", user=None, session=None, **body):
        headers = idp.headers(user, "recommendation") if user else {}
        if session:
            headers["X-Session-Id"] = session
        r = client.post("/v1/recommendations", json={"slot": slot, **body}, headers=headers)
        assert r.status_code == 200, r.text
        return r.json()
    return _recommend
