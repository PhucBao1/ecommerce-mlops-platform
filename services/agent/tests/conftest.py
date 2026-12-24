"""Postgres thật; API nghiệp vụ, Keycloak và LLM giả lập ở tầng HTTP / tầng model."""

import json
import re
from pathlib import Path

import httpx
import numpy as np
import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all
from langchain_core.messages import AIMessageChunk

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from agent_api.settings import get_settings

    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    monkeypatch.setenv("AGENT_WRITE_TOOLS_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class ScriptedLLM:
    """Mỗi lần gọi trả một bước trong `steps`: chuỗi, (chuỗi, [lời gọi tool]) hoặc exception."""

    def __init__(self):
        self.steps, self.prompts, self.bound = [], [], []

    def bind(self, **kwargs):
        self.bound.append(kwargs)
        return self

    def stream(self, messages):
        self.prompts.append(messages)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        text, calls = step if isinstance(step, tuple) else (step, [])
        for piece in re.findall(r"\S+\s*", text):
            yield AIMessageChunk(content=piece)
        for i, (name, args) in enumerate(calls):
            yield AIMessageChunk(content="", tool_call_chunks=[{
                "name": name, "args": args if isinstance(args, str) else json.dumps(args), "id": f"call_{len(self.prompts)}_{i}", "index": i}])
        yield AIMessageChunk(content="", response_metadata={"cost_usd": 0.001},
                             usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})


class FakeRedis:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def mget(self, keys):
        return [self.data.get(k) for k in keys]

    def incr(self, key):
        self.data[key] = int(self.data.get(key, 0)) + 1
        return self.data[key]

    def incrbyfloat(self, key, value):
        self.data[key] = float(self.data.get(key, 0)) + value

    def expire(self, key, seconds):
        pass

    def pipeline(self):
        return self

    def execute(self):
        pass


class FakeShop:
    """Các API nghiệp vụ và endpoint đổi token của Keycloak."""

    def __init__(self):
        self.calls, self.exchanges, self.replies = [], [], {}
        self.mode, self.memory = 1, False
        self.cart, self.mandates, self.seen_keys = {}, {}, set()
        self.orders = []
        self.products = {i: product(i) for i in ("prd_1", "prd_2")}

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/protocol/openid-connect/token"):
            form = dict(httpx.QueryParams(request.content.decode()))
            self.exchanges.append(form)
            return httpx.Response(200, json={"access_token": f"{form['audience']}|{form['scope']}", "expires_in": 300})
        self.calls.append((request.url.host, request.method, path, request.headers.get("Authorization")))
        if path in self.replies:
            reply = self.replies[path]
            if isinstance(reply, Exception):
                raise reply
            return httpx.Response(reply[0], json=reply[1])
        if path == "/v1/users/me/delegations":
            return httpx.Response(200, json={"items": [{"mode": self.mode}] if self.mode > 1 else []})
        if path == "/v1/users/me/consents":
            return httpx.Response(200, json={"agent_memory": self.memory})
        if path.startswith("/v1/carts/me"):
            return self.edit_cart(request, path)
        if path == "/v1/variants":
            v = request.url.params["ids"]
            p = self.products.get(v.removeprefix("var_"))
            return httpx.Response(200, json={"items": [
                {"variant_id": v, "product_id": p["id"], "title": p["title"], "price_cents": p["price_cents"]}] if p else []})
        if path == "/v1/mandates/cart":
            items = json.loads(request.content)["items"]
            m = {"id": f"mnd_{len(self.mandates)}", "kind": "closed", "status": "PENDING_APPROVAL",
                 "total_cents": sum(i["unit_price_cents"] * i["quantity"] for i in items)}
            self.mandates[m["id"]] = m
            return httpx.Response(201, json=m)
        if path == "/v1/checkout:by-mandate":
            body = json.loads(request.content)
            self.orders.append(body)
            return httpx.Response(201, json={"order_id": "ord_1", "status": "CONFIRMED", "total_cents": body["expected_total_cents"]})
        if path == "/v1/categories":
            return httpx.Response(200, json={"items": [{"id": "cat_1", "name": "Electronics"}]})
        if path == "/v1/users/me/mandates":
            return httpx.Response(200, json={"items": list(self.mandates.values())})
        if path == "/v1/search":
            return httpx.Response(200, json={"items": list(self.products.values()), "total": len(self.products)})
        if path == "/v1/products":
            ids = request.url.params["ids"].split(",")
            return httpx.Response(200, json={"items": [self.products[i] for i in ids if i in self.products]})
        if path == "/v1/stock":
            return httpx.Response(200, json={"items": [{"variant_id": v, "availability": "IN_STOCK"}
                                                       for v in request.url.params["variant_ids"].split(",")]})
        if path.endswith("/reviews/summary"):
            return httpx.Response(200, json={"review_count": 1, "rating_avg": 4.0, "stars": [0, 0, 0, 1, 0]})
        if path.endswith("/reviews"):
            return httpx.Response(200, json={"items": [review()]})
        if path.startswith("/v1/products/"):
            return httpx.Response(200, json=self.products[path.rsplit("/", 1)[1]])
        return httpx.Response(404, json={"code": "NOT_FOUND", "detail": "Không tìm thấy"})


    def edit_cart(self, request, path):
        """Như cart-order: POST cộng dồn, nhưng cùng Idempotency-Key thì chỉ một lần."""
        if request.method == "POST":
            body, key = json.loads(request.content), request.headers["Idempotency-Key"]
            if key not in self.seen_keys:
                self.seen_keys.add(key)
                self.cart[body["variant_id"]] = self.cart.get(body["variant_id"], 0) + body["quantity"]
        elif request.method == "PATCH":
            self.cart[path.rsplit("/", 1)[1]] = json.loads(request.content)["quantity"]
        elif request.method == "DELETE":
            self.cart.pop(path.rsplit("/", 1)[1], None)
        lines = [{"variant_id": v, "product_id": v.removeprefix("var_"), "title": f"Headphones {v}", "unit_price_cents": 4599,
                  "quantity": q, "availability": "IN_STOCK", "available": 10} for v, q in self.cart.items()]
        return httpx.Response(200, json={"items": lines, "item_count": sum(self.cart.values()),
                                         "total_cents": 4599 * sum(self.cart.values())})

    def wrote(self):
        """Các lệnh ghi đã tới API nghiệp vụ."""
        return [(m, p) for host, m, p, _ in self.calls if host == "cart-order" and m != "GET"]


def product(i, **kw):
    return {"id": i, "title": f"Headphones {i}", "brand": "Acme", "price_cents": 4599, "default_variant_id": f"var_{i}",
            "rating_avg": 4.4, "rating_count": 12, "in_stock": True, "thumbnail_url": None, "features": ["ANC"],
            "description": "Great", "attributes": [{"key": "Color", "value": "Black"}],
            "category_path": [{"name": "Electronics"}], "variants": [{"id": f"var_{i}", "price_cents": 4599, "attributes": {}}], **kw}


def review(**kw):
    return {"id": "rev_1", "rating": 4, "title": "Good", "content": "Works well", "author_name": "Jane D.",
            "is_verified_purchase": True, **kw}


class FakeEmbedder:
    """Túi từ, đủ để đoạn chứa đúng từ khóa đứng trên."""

    def _one(self, text):
        import hashlib

        v = np.zeros(512)
        for w in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 512] += 1
        return v / (np.linalg.norm(v) or 1)

    def query(self, text):
        return self._one(text)

    def passages(self, texts):
        return np.array([self._one(t) for t in texts])


@pytest.fixture(scope="session")
def policies():
    from agent_api.policies import PolicyIndex, load

    return PolicyIndex(load(ROOT / "kb-docs/policies"), FakeEmbedder())


@pytest.fixture(scope="session")
def database():
    from agent_api.db import db
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini")
    db.engine = create_engine(url)
    pool = ConnectionPool(url.replace("+psycopg", ""), min_size=1, max_size=5, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    db.checkpointer = PostgresSaver(pool)
    db.checkpointer.setup()
    yield db
    pool.close()
    db.engine.dispose()
    container.stop()


class Chat:
    """Một khách đang chat; `say` trả danh sách chunk của stream."""

    def __init__(self, client, headers):
        self.client, self.headers = client, headers

    def open(self):
        r = self.client.post("/v1/conversations", json={}, headers=self.headers)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def decide(self, action_id, verb="approve"):
        return self.client.post(f"/v1/agent-actions/{action_id}:{verb}", headers=self.headers)

    def approve(self, action_id, verb="approve"):
        return self.read(self.decide(action_id, verb))

    def say(self, conversation, text):
        return self.read(self.client.post(f"/v1/conversations/{conversation}/messages", json={"text": text}, headers=self.headers))

    @staticmethod
    def read(r):
        assert r.status_code == 200, r.text
        assert r.headers["x-vercel-ai-ui-message-stream"] == "v1"
        frames = [f.removeprefix("data: ") for f in r.text.strip().split("\n\n")]
        assert frames[-1] == "[DONE]"
        return [json.loads(f) for f in frames[:-1]]

    def history(self, conversation):
        r = self.client.get(f"/v1/conversations/{conversation}", headers=self.headers)
        assert r.status_code == 200, r.text
        return r.json()["messages"]


@pytest.fixture
def llm():
    return ScriptedLLM()


@pytest.fixture
def shop():
    return FakeShop()


@pytest.fixture
def redis():
    return FakeRedis()


@pytest.fixture
def app(database, policies, llm, shop, redis, monkeypatch):
    from agent_api import prompt_registry
    from agent_api.clients import Backends, get_backends
    from agent_api.db import get_checkpointer
    from agent_api.llm import get_llm
    from agent_api.main import app
    from agent_api.policies import get_policies

    truncate_all(database.engine, keep=("alembic_version", "checkpoint_migrations"))
    for module in ("cost_guard", "guardrails", "prompt_registry"):
        monkeypatch.setattr(f"agent_api.{module}.get_redis", lambda *a, **k: redis)
    monkeypatch.setattr(prompt_registry, "_cache", None)
    backends = Backends(transport=httpx.MockTransport(shop.handle))
    app.dependency_overrides = {get_llm: lambda: llm, get_backends: lambda: backends, get_policies: lambda: policies,
                                get_checkpointer: lambda: database.checkpointer}
    yield app
    app.dependency_overrides = {}


@pytest.fixture
def customer(app):
    from fastapi.testclient import TestClient

    idp = FakeIdP()
    idp.override(app, "agent-buyer")
    client = TestClient(app)
    return lambda sub="u1", **claims: Chat(client, idp.headers(sub, "agent-buyer", **claims))


def types(chunks):
    return [c["type"] for c in chunks]


def cards_of(chunks):
    return [c["data"] for c in chunks if c["type"] == "data-action"]


def text_of(chunks):
    return "".join(c["delta"] for c in chunks if c["type"] == "text-delta")
