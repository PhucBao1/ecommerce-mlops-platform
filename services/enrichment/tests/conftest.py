"""Postgres thật; LLM và catalog giả ở tầng HTTP/hàm gọi."""

import json
from pathlib import Path

import httpx
import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all

ROOT = Path(__file__).resolve().parents[3]
HEADPHONES = ["Electronics", "Headphones, Earbuds & Accessories", "Headphones & Earbuds"]
SELLER = "sel_me"


@pytest.fixture(scope="session", autouse=True)
def _settings():
    from enrichment.settings import get_settings

    patch = pytest.MonkeyPatch()
    patch.setenv("TAXONOMY_DIR", str(ROOT / "configs/taxonomy"))
    get_settings.cache_clear()
    yield
    patch.undo()


@pytest.fixture(scope="session")
def database():
    from enrichment.db import db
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
def client(database, idp):
    from enrichment.main import app
    from fastapi.testclient import TestClient

    truncate_all(database.engine)
    idp.override(app, "enrichment")
    return TestClient(app)


@pytest.fixture
def call(client, idp):
    def _call(method, path, body=None, *, seller=SELLER, roles=("seller",), azp="seller", **claims):
        claims = {**claims, **({"seller_id": seller} if seller else {})}
        return client.request(method, path, json=body, headers=idp.headers("user-1", "enrichment", azp=azp, roles=roles, **claims))
    return _call


@pytest.fixture
def product(client, database):
    """Phát một bản sản phẩm qua đúng `EventProcessor` của worker."""
    from ecom_events.consumer import HANDLERS, EventProcessor
    from ecom_events.envelope import Actor, build_envelope
    from enrichment import consumers  # noqa: F401

    versions: dict[str, int] = {}

    def _product(product_id="prd_1", *, by="user", version=None, **fields):
        versions[product_id] = version or versions.get(product_id, 0) + 1
        payload = {
            "product_id": product_id, "variant_id": f"var_{product_id}", "source_id": product_id, "title": "Acme Buds",
            "brand": None, "category_id": "c", "category_ids": ["c"], "category_path": HEADPHONES,
            "features": ["Wireless earbuds with Bluetooth 5.0", "Color: Black"], "attributes": {}, "price_cents": 100,
            "currency": "USD", "thumbnail_url": None, "rating_avg": 0.0, "rating_count": 0, "status": "ACTIVE",
            "version": versions[product_id], "seller_id": SELLER, "description": "", **fields}
        event = build_envelope("catalog.product.upserted.v1", payload, producer="catalog", actor=Actor(type=by, id="user-1"))
        found = next(h for h in HANDLERS if h.topic == event.topic)
        decoder = type("D", (), {"decode": staticmethod(lambda *_: event)})()
        assert EventProcessor(found, decoder, None, session_factory=database.factory, backoff=()).process(
            event.topic, b"k", b"v") == "processed"
    return _product


class FakeLLM:
    """Trả lời theo `answers`; `status` khác 200 để giả lỗi gateway."""

    def __init__(self):
        self.answers = {"form": {"value": "In Ear", "evidence": "Wireless earbuds"},
                        "connection": {"value": ["Wireless"], "evidence": "Wireless earbuds with Bluetooth 5.0"},
                        "color": {"value": "Black", "evidence": "Color: Black"}}
        self.status, self.body, self.requests, self.on_call = 200, None, [], None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        if self.on_call:
            self.on_call()
        if self.status != 200:
            return httpx.Response(self.status, json=self.body or {"error": {"type": "server_error"}})
        return httpx.Response(200, headers={"x-litellm-response-cost": "0.0002", "x-litellm-model-name": "m"},
                              json={"choices": [{"message": {"content": json.dumps(self.answers)}}]})


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    http = httpx.Client(base_url="http://gateway", transport=httpx.MockTransport(fake))
    monkeypatch.setattr("enrichment.extract._http", lambda: http)
    return fake


class FakeCatalog:
    def __init__(self):
        self.calls, self.refuse = [], False

    def request(self, method, path, json):
        self.calls.append((path, json["attributes"]))
        written = [] if self.refuse else [a["key"] for a in json["attributes"]]
        return httpx.Response(200, json={"written": written}, request=httpx.Request(method, "http://catalog" + path))


@pytest.fixture
def catalog(monkeypatch):
    fake = FakeCatalog()
    monkeypatch.setattr("enrichment.pipeline._catalog", lambda: fake)
    return fake


@pytest.fixture
def budget(monkeypatch):
    """Phần ngân sách còn lại; đổi `budget["left"]` giữa chừng."""
    state = {"left": 1.0}
    monkeypatch.setattr("enrichment.pipeline.budget_left", lambda: state["left"])
    return state


@pytest.fixture
def measured(monkeypatch):
    """Đặt số đo precision giả cho nhánh tai nghe."""
    def _measured(**precision):
        rows = {k: {"precision": p, "scored": n} for k, (p, n) in precision.items()}
        monkeypatch.setattr("enrichment.quality._measured", lambda: {"headphone": rows})
    return _measured
