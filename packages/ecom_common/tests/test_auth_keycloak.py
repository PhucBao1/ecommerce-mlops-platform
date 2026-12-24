"""Spike token cho agent trên Keycloak thật (US-0.5, design doc identity-and-auth 4.3).

Cần stack core đang chạy và env giống .env (secret client, mật khẩu user mẫu):

    make up
    set -a; . ./.env; set +a
    uv run pytest packages/ecom_common/tests/test_auth_keycloak.py

Không có Keycloak hoặc thiếu env → skip.
"""

import os

import pytest
import requests
from ecom_common import auth

ISSUER = os.getenv("OIDC_ISSUER", "http://auth.localhost/realms/ecom")
TOKEN_URL = f"{ISSUER}/protocol/openid-connect/token"
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:access_token"

USER_PASSWORD = os.getenv("KC_DEV_USER_PASSWORD")
AGENT_BUYER_SECRET = os.getenv("KC_CLIENT_SECRET_AGENT_BUYER")


def _keycloak_up() -> bool:
    try:
        return requests.get(f"{ISSUER}/.well-known/openid-configuration", timeout=3).ok
    except requests.RequestException:
        return False


pytestmark = pytest.mark.skipif(
    not (USER_PASSWORD and AGENT_BUYER_SECRET and _keycloak_up()),
    reason="cần Keycloak đang chạy + KC_DEV_USER_PASSWORD, KC_CLIENT_SECRET_AGENT_BUYER",
)


def _post(data, client_auth=None):
    return requests.post(TOKEN_URL, data=data, auth=client_auth, timeout=10)


@pytest.fixture(scope="module")
def user_token():
    # dev-cli: client chỉ có ở realm dev, mang audience agent-buyer như storefront
    r = _post({"grant_type": "password", "client_id": "dev-cli",
               "username": "buyer1", "password": USER_PASSWORD})
    r.raise_for_status()
    return r.json()["access_token"]


def exchange(subject_token, **params):
    data = {"grant_type": TOKEN_EXCHANGE, "subject_token": subject_token,
            "subject_token_type": ACCESS_TOKEN_TYPE, **params}
    return _post(data, client_auth=("agent-buyer", AGENT_BUYER_SECRET))


def verifier(audience):
    return auth.JWTVerifier(ISSUER, audience)


def test_us_0_5_ac1_exchange_narrow_token(user_token):
    r = exchange(user_token, audience="cart-order", scope="cart:write")
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]

    claims = auth.jwt.decode(token, options={"verify_signature": False})
    user_claims = auth.jwt.decode(user_token, options={"verify_signature": False})
    assert claims["sub"] == user_claims["sub"]
    assert claims["azp"] == "agent-buyer"
    assert claims["aud"] == "cart-order"
    assert claims["scope"].split() == ["cart:write"]
    # Hết hạn cùng token gốc (design doc 4.1)
    assert claims["exp"] <= user_claims["exp"]

    p = verifier("cart-order").verify(token)
    assert p.actor == auth.Actor(type="agent", id="agent-buyer", on_behalf_of=p.user_id)
    assert p.scopes == ["cart:write"]


@pytest.mark.parametrize("audience, scope", [
    ("cart-order", "cart:read"), ("cart-order", "order:read"), ("cart-order", "order:cancel"),
    ("identity", "delegation:read"), ("identity", "mandate:propose"), ("recommendation", "recommendation:read"),
])
def test_agent_buyer_scopes_reach_only_their_service(user_token, audience, scope):
    """Thiếu scope thì chạy `make idp-sync`: Keycloak không import lại realm đã có."""
    r = exchange(user_token, audience=audience, scope=scope)
    assert r.status_code == 200, r.text
    claims = auth.jwt.decode(r.json()["access_token"], options={"verify_signature": False})
    assert (claims["aud"], claims["scope"]) == (audience, scope)


def test_us_0_5_ac2_exchanged_token_rejected_by_other_service(user_token):
    token = exchange(user_token, audience="cart-order", scope="cart:write").json()["access_token"]
    with pytest.raises(auth.AuthError) as e:
        verifier("catalog").verify(token)
    assert e.value.status_code == 401


def test_us_0_5_scope_outside_agent_client_refused(user_token):
    """agent-buyer không xin được scope của seller."""
    r = exchange(user_token, audience="catalog", scope="seller:price:write")
    assert r.status_code == 400
    assert r.json()["error"] == "invalid_scope"


def test_us_0_5_audience_needs_matching_scope(user_token):
    """Không có scope trỏ tới catalog → không đổi được token cho catalog."""
    r = exchange(user_token, audience="catalog", scope="cart:write")
    assert r.status_code == 400


def test_us_0_5_wrong_agent_secret_refused(user_token):
    data = {"grant_type": TOKEN_EXCHANGE, "subject_token": user_token,
            "subject_token_type": ACCESS_TOKEN_TYPE, "scope": "cart:write"}
    r = _post(data, client_auth=("agent-buyer", "sai-secret"))
    assert r.status_code in (400, 401)


def test_us_0_4_user_token_verified_via_real_jwks(user_token):
    # Token user có aud agent-buyer (mapper) → agent xác minh được token user gửi tới
    p = verifier("agent-buyer").verify(user_token)
    assert p.actor.type == "user"
    assert "buyer" in p.roles
