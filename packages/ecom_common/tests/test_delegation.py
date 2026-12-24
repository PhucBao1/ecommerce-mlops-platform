"""require_delegation — identity-and-auth 4.3, US-2.6 AC1."""

import httpx
import pytest
from ecom_common.auth import Actor, Principal, current_principal
from ecom_common.delegation import Delegations, get_delegations, require_delegation
from ecom_common.mandates import cart_hash
from ecom_common.problems import install_problem_handlers
from ecom_common.service_client import ServiceClient
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient


class Identity:
    def __init__(self):
        self.mode, self.status, self.calls = 2, 200, 0

    def __call__(self, request):
        self.calls += 1
        assert dict(request.url.params) == {"user": "u-1", "agent": "agent-buyer"}
        return httpx.Response(self.status, json={"mode": self.mode})


@pytest.fixture
def identity():
    return Identity()


def make_client(identity, *, agent=True, ttl=5.0, fresh=False):
    app = FastAPI()
    install_problem_handlers(app)
    actor = Actor(type="agent", id="agent-buyer", on_behalf_of="u-1") if agent else Actor(type="user", id="u-1")
    delegations = Delegations(ServiceClient("http://identity", retries=0, transport=httpx.MockTransport(identity)), ttl=ttl)
    app.dependency_overrides[current_principal] = lambda: Principal(user_id="u-1", actor=actor)
    app.dependency_overrides[get_delegations] = lambda: delegations
    app.get("/write", dependencies=[Depends(require_delegation(2, fresh=fresh))])(lambda: {"ok": True})
    return TestClient(app)


def test_mode_below_minimum_is_forbidden(identity):
    identity.mode = 1
    r = make_client(identity).get("/write")
    assert r.status_code == 403 and r.json()["code"] == "DELEGATION_MODE"


def test_enough_mode_passes_and_is_cached(identity):
    client = make_client(identity)
    assert [client.get("/write").status_code for _ in range(3)] == [200] * 3
    assert identity.calls == 1


@pytest.mark.parametrize("options", [{"ttl": 0}, {"fresh": True}])
def test_us_2_6_ac1_revocation_is_seen(identity, options):
    client = make_client(identity, **options)
    assert client.get("/write").status_code == 200
    identity.mode = 1
    assert client.get("/write").status_code == 403


def test_identity_down_means_no(identity):
    identity.status = 500
    r = make_client(identity).get("/write")
    assert r.status_code == 503 and r.json()["code"] == "DELEGATION_UNAVAILABLE"


def test_user_is_not_checked(identity):
    assert make_client(identity, agent=False).get("/write").status_code == 200
    assert identity.calls == 0


def test_cart_hash_depends_on_what_is_bought():
    a = {"variant_id": "a", "quantity": 1, "unit_price_cents": 100}
    b = {"variant_id": "b", "quantity": 2, "unit_price_cents": 50}
    assert cart_hash([a, b]) == cart_hash([{**b, "title": "x"}, a])
    assert len({cart_hash([a, b]), cart_hash([a]), cart_hash([a, {**b, "quantity": 1}]), cart_hash([a, {**b, "unit_price_cents": 51}])}) == 4
