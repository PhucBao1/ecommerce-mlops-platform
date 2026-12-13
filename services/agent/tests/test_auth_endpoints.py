"""
US-0.4 trên agent_api thật: danh tính chỉ lấy từ JWT, không từ body.

Lỗ hổng trước đây: /chat/stream và /feedback nhận `customer_id` trong body →
ai biết customer_id của người khác thì đọc được lịch sử hội thoại, sở thích và
gợi ý cá nhân hoá của họ (agent-v2 mục 1). Test dùng app FastAPI thật của
main.py, thay Redis/LLM/Kafka bằng giả, khoá JWT tự sinh (không cần Keycloak).
"""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

main = pytest.importorskip("agent_api.main", reason="thiếu dependency của agent_api")

from ecom_common import auth  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ISSUER = "http://auth.localhost/realms/ecom"
USER_A = "aaaaaaaa-0000-4000-8000-00000000000a"
USER_B = "bbbbbbbb-0000-4000-8000-00000000000b"
IDP_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeJWKClient:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=IDP_KEY.public_key())


def token_for(sub, key=IDP_KEY, aud="agent-buyer"):
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": aud, "sub": sub, "azp": "storefront",
              "iat": now, "exp": now + 300, "realm_access": {"roles": ["buyer"]}}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


class _Allow:
    allowed = True
    reason = None


class _FakeGuardrails:
    def check_input(self, message, customer_id):
        return _Allow()

    def check_output(self, text):
        return text


class _FakeMemory:
    def __init__(self):
        self.seen = []

    def build_preference_context(self, customer_id):
        self.seen.append(("pref", customer_id))
        return ""

    def append_turn(self, customer_id, role, content):
        self.seen.append(("turn", customer_id))

    def update_preferences(self, customer_id, tool, args):
        self.seen.append(("pref_update", customer_id))


class _FakeProducer:
    def __init__(self):
        self.messages = []

    def produce(self, topic, key, value):
        self.messages.append((topic, key, value))

    def poll(self, timeout):
        return 0


@pytest.fixture
def agent(monkeypatch):
    graph_calls = []

    async def fake_run_graph_stream(customer_id, **kwargs):
        graph_calls.append(customer_id)
        yield {"type": "done", "full_response": "ok", "tool_calls": []}

    memory = _FakeMemory()
    producer = _FakeProducer()
    monkeypatch.setattr(main, "check_ip_rate_limit", lambda request: True)
    monkeypatch.setattr(main, "check_budget", lambda customer_id: _Allow())
    monkeypatch.setattr(main, "policy_engine", SimpleNamespace(check=lambda m: _Allow()))
    monkeypatch.setattr(main, "guardrails", _FakeGuardrails())
    monkeypatch.setattr(main, "memory_store", memory)
    monkeypatch.setattr(main, "_is_kb_query", lambda m: False)
    monkeypatch.setattr(main, "run_graph_stream", fake_run_graph_stream)
    monkeypatch.setattr(main, "_feedback_producer", producer)
    main.app.dependency_overrides[auth.get_verifier] = lambda: auth.JWTVerifier(
        ISSUER, "agent-buyer", jwk_client=_FakeJWKClient()
    )
    # Không dùng `with TestClient(...)` → lifespan (model, Qdrant, Redis) không chạy
    yield SimpleNamespace(client=TestClient(main.app), graph_calls=graph_calls,
                          memory=memory, producer=producer)
    main.app.dependency_overrides.clear()


def test_us_0_4_ac1_chat_without_token_401(agent):
    r = agent.client.post("/chat/stream", json={"message": "tìm áo thun"})
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHENTICATED"
    assert agent.graph_calls == []


def test_us_0_4_ac1_feedback_without_token_401(agent):
    r = agent.client.post("/feedback", json={"product_id": "p1", "action": "click"})
    assert r.status_code == 401
    assert agent.producer.messages == []


def test_us_0_4_ac2_chat_ignores_customer_id_in_body(agent):
    r = agent.client.post(
        "/chat/stream",
        json={"customer_id": USER_B, "message": "gợi ý cho tui"},
        headers=bearer(token_for(USER_A)),
    )
    assert r.status_code == 200
    assert '"type": "done"' in r.text
    # Graph (thread LangGraph + InjectedState cho get_recommendations) chạy cho A
    assert agent.graph_calls == [USER_A]
    # Lịch sử/sở thích đọc và ghi theo A, không bao giờ B
    assert {cid for _, cid in agent.memory.seen} == {USER_A}


def test_us_0_4_ac2_feedback_keyed_by_token_subject(agent):
    r = agent.client.post(
        "/feedback",
        json={"customer_id": USER_B, "product_id": "p1", "action": "click"},
        headers=bearer(token_for(USER_A)),
    )
    assert r.status_code == 200
    [(topic, key, value)] = agent.producer.messages
    assert topic == "agent_feedback"
    assert key == USER_A
    assert USER_B.encode() not in value


def test_chat_works_without_customer_id_field(agent):
    r = agent.client.post(
        "/chat/stream", json={"message": "tìm áo thun"}, headers=bearer(token_for(USER_A))
    )
    assert r.status_code == 200
    assert agent.graph_calls == [USER_A]


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(lambda: token_for(USER_A, key=OTHER_KEY), id="wrong-signature"),
        pytest.param(lambda: token_for(USER_A, aud="cart-order"), id="wrong-aud"),
    ],
)
def test_us_0_4_ac3_bad_token_401(agent, token):
    r = agent.client.post("/chat/stream", json={"message": "hi"}, headers=bearer(token()))
    assert r.status_code == 401
    assert r.json()["code"] == "INVALID_TOKEN"
    assert agent.graph_calls == []


def test_search_stays_public(agent, monkeypatch):
    """/search không cần danh tính (RAG trên catalog chung)."""
    monkeypatch.setattr(main, "semantic_cache", SimpleNamespace(lookup=lambda q: [], store=lambda q, r: None))
    monkeypatch.setattr(main, "rag_pipeline", SimpleNamespace(search=lambda q, **kw: []))
    assert agent.client.get("/search", params={"q": "áo"}).status_code == 200
