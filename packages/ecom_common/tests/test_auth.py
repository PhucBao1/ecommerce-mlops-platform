"""ecom_common.auth — xác minh JWT bằng khóa RSA tự sinh (không cần Keycloak).

Ca kiểm với Keycloak thật (token exchange cho agent, US-0.5): test_auth_keycloak.py.
"""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from ecom_common import auth
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

ISSUER = "http://auth.localhost/realms/ecom"
AUDIENCE = "cart-order"
USER = "b1e2f12f-0000-4000-8000-000000000001"


def _rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


IDP_KEY = _rsa_key()
OTHER_KEY = _rsa_key()


class _FakeJWKClient:
    """Thay PyJWKClient: luôn trả khóa công khai của IdP giả."""

    class _Key:
        key = IDP_KEY.public_key()

    def get_signing_key_from_jwt(self, token):
        return self._Key()


class _DownJWKClient:
    def get_signing_key_from_jwt(self, token):
        raise jwt.PyJWKClientConnectionError("connection refused")


def make_token(key=IDP_KEY, **overrides):
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": USER,
        "azp": "storefront",
        "iat": now,
        "exp": now + 300,
        "scope": "openid profile email",
        "realm_access": {"roles": ["default-roles-ecom", "buyer"]},
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


class AddItem(BaseModel):
    variant_id: str
    customer_id: str | None = None  # client cũ còn gửi — phải bị bỏ qua


@pytest.fixture
def client():
    app = FastAPI()
    auth.install_auth_error_handler(app)
    app.dependency_overrides[auth.get_verifier] = lambda: auth.JWTVerifier(
        ISSUER, AUDIENCE, jwk_client=_FakeJWKClient()
    )

    @app.get("/me")
    def me(p: auth.Principal = Depends(auth.current_principal)):
        return p.model_dump()

    @app.post("/carts/me/items", dependencies=[Depends(auth.require_scope("cart:write"))])
    def add_item(body: AddItem, p: auth.Principal = Depends(auth.current_principal)):
        return {"cart_owner": p.user_id, "variant_id": body.variant_id}

    @app.get("/seller/stock")
    def stock(p: auth.Principal = Depends(auth.require_role("seller"))):
        return {"seller_id": p.seller_id}

    return TestClient(app), app


# --- US-0.4: API xác minh JWT ---------------------------------------------------------


def test_us_0_4_ac1_missing_token_401_problem_details(client):
    c, _ = client
    r = c.get("/me")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.headers["www-authenticate"] == "Bearer"
    body = r.json()
    assert body["code"] == "UNAUTHENTICATED"
    assert body["status"] == 401
    assert {"type", "title", "detail", "trace_id"} <= body.keys()


def test_us_0_4_ac2_customer_id_in_body_ignored(client):
    c, _ = client
    r = c.post(
        "/carts/me/items",
        json={"variant_id": "var_1", "customer_id": "someone-else"},
        headers=bearer(make_token()),
    )
    assert r.status_code == 200
    assert r.json()["cart_owner"] == USER


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(lambda: make_token(key=OTHER_KEY), id="wrong-signature"),
        pytest.param(lambda: make_token(aud="catalog"), id="wrong-aud"),
        pytest.param(lambda: make_token(iss="http://evil.localhost/realms/ecom"), id="wrong-iss"),
        pytest.param(lambda: make_token(exp=int(time.time()) - 120), id="expired"),
        pytest.param(lambda: make_token(sub=None), id="no-sub"),
        pytest.param(lambda: "not-a-jwt", id="garbage"),
    ],
)
def test_us_0_4_ac3_invalid_token_401(client, token):
    c, _ = client
    r = c.get("/me", headers=bearer(token()))
    assert r.status_code == 401
    assert r.json()["code"] == "INVALID_TOKEN"


def test_hs256_token_rejected(client):
    """Không cho đổi thuật toán sang HMAC (tấn công alg confusion)."""
    c, _ = client
    now = int(time.time())
    forged = jwt.encode(
        {"iss": ISSUER, "aud": AUDIENCE, "sub": USER, "iat": now, "exp": now + 60},
        "secret-dung-de-ky-gia-mao-token-cho-du-32-byte",
        algorithm="HS256",
    )
    assert c.get("/me", headers=bearer(forged)).status_code == 401


def test_jwks_unreachable_is_503_not_401(client):
    c, app = client
    app.dependency_overrides[auth.get_verifier] = lambda: auth.JWTVerifier(
        ISSUER, AUDIENCE, jwk_client=_DownJWKClient()
    )
    assert c.get("/me", headers=bearer(make_token())).status_code == 503


# --- Principal và actor ---------------------------------------------------------------


def test_user_principal_from_token(client):
    c, _ = client
    body = c.get("/me", headers=bearer(make_token())).json()
    assert body["user_id"] == USER
    assert "buyer" in body["roles"]
    assert body["actor"] == {"type": "user", "id": USER, "on_behalf_of": None}


def test_us_0_5_agent_actor_from_azp(client):
    c, _ = client
    token = make_token(azp="agent-buyer", scope="cart:write")
    body = c.get("/me", headers=bearer(token)).json()
    assert body["user_id"] == USER
    assert body["actor"] == {"type": "agent", "id": "agent-buyer", "on_behalf_of": USER}
    assert body["scopes"] == ["cart:write"]


def test_profile_claims_from_token():
    p = auth.principal_from_claims(
        {"sub": USER, "azp": "storefront", "email": "a@example.test", "name": "A B",
         "preferred_username": "buyer1"}
    )
    assert (p.email, p.name, p.username) == ("a@example.test", "A B", "buyer1")
    assert "a@example.test" not in repr(p)  # không lọt PII qua log repr


def test_require_user_actor_rejects_agent(client):
    c, app = client

    @app.get("/profile")
    def profile(p: auth.Principal = Depends(auth.require_user_actor)):
        return {"user_id": p.user_id}

    assert c.get("/profile", headers=bearer(make_token())).status_code == 200
    r = c.get("/profile", headers=bearer(make_token(azp="agent-buyer", scope="cart:write")))
    assert r.status_code == 403
    assert r.json()["code"] == "USER_TOKEN_REQUIRED"


def test_service_account_actor():
    p = auth.principal_from_claims({"sub": "sa-1", "azp": "svc-cart-order"})
    assert p.actor.type == "service"
    assert p.actor.id == "svc-cart-order"


# --- require_scope / require_role -----------------------------------------------------


def test_agent_without_scope_403(client):
    c, _ = client
    token = make_token(azp="agent-buyer", scope="order:read")
    r = c.post("/carts/me/items", json={"variant_id": "v"}, headers=bearer(token))
    assert r.status_code == 403
    assert r.json()["code"] == "SCOPE_REQUIRED"


def test_agent_with_scope_ok(client):
    c, _ = client
    token = make_token(azp="agent-buyer", scope="cart:write")
    r = c.post("/carts/me/items", json={"variant_id": "v"}, headers=bearer(token))
    assert r.status_code == 200
    assert r.json()["cart_owner"] == USER


def test_user_token_not_limited_by_scope(client):
    """User tự làm: token của app không có scope nghiệp vụ, giới hạn bằng vai trò."""
    c, _ = client
    r = c.post("/carts/me/items", json={"variant_id": "v"}, headers=bearer(make_token()))
    assert r.status_code == 200


def test_require_role_403_for_buyer(client):
    c, _ = client
    r = c.get("/seller/stock", headers=bearer(make_token()))
    assert r.status_code == 403
    assert r.json()["code"] == "ROLE_REQUIRED"


def test_require_role_ok_with_seller_id(client):
    c, _ = client
    token = make_token(realm_access={"roles": ["buyer", "seller"]}, seller_id="s-0001")
    r = c.get("/seller/stock", headers=bearer(token))
    assert r.status_code == 200
    assert r.json() == {"seller_id": "s-0001"}


# --- cấu hình -------------------------------------------------------------------------


def test_get_verifier_requires_audience(monkeypatch):
    monkeypatch.delenv("OIDC_AUDIENCE", raising=False)
    auth.get_verifier.cache_clear()
    with pytest.raises(RuntimeError, match="OIDC_AUDIENCE"):
        auth.get_verifier()


def test_get_verifier_jwks_url_from_issuer(monkeypatch):
    monkeypatch.setenv("OIDC_AUDIENCE", "cart-order")
    monkeypatch.delenv("OIDC_JWKS_URL", raising=False)
    auth.get_verifier.cache_clear()
    try:
        v = auth.get_verifier()
        assert v.audience == "cart-order"
        assert v.jwk_client.uri == f"{ISSUER}/protocol/openid-connect/certs"
    finally:
        auth.get_verifier.cache_clear()


def test_require_seller(client):
    """Cần vai trò và gian hàng; agent chỉ vào được endpoint nêu rõ scope."""
    def principal(**kw):
        claims = {"sub": "u1", "azp": "seller", "seller_id": "s-1", "realm_access": {"roles": ["seller"]}, **kw}
        return auth.principal_from_claims(claims)

    own, shared = auth.require_seller(), auth.require_seller("seller:price:write")
    assert own(principal()).seller_id == "s-1" and shared(principal())
    agent = principal(azp="agent-seller", scope="seller:price:write")
    assert shared(agent).is_agent
    for check, who, code in ((own, agent, "USER_TOKEN_REQUIRED"),
                             (shared, principal(azp="agent-seller"), "SCOPE_REQUIRED"),
                             (own, principal(seller_id=None), "SELLER_REQUIRED"),
                             (own, principal(realm_access={"roles": ["buyer"]}), "SELLER_REQUIRED"),
                             (own, principal(azp="svc-cart-order"), "SELLER_REQUIRED")):
        with pytest.raises(auth.AuthError) as error:
            check(who)
        assert error.value.code == code
