"""Email người nhận chỉ cho notification, chỉ địa chỉ đã xác minh (design doc notification 4.2)."""

import httpx
import pytest
from ecom_common.testing import FakeIdP

USER = {"enabled": True, "emailVerified": True, "email": "u1@example.test", "firstName": "Minh"}


@pytest.fixture
def ask(client):
    from identity.contacts import get_keycloak
    from identity.main import app

    idp = FakeIdP()
    idp.override(app, "identity")

    def _ask(status=200, user=None, azp="svc-notification"):
        class Keycloak:
            def request(self, method, path):
                return httpx.Response(status, json=user or {}, request=httpx.Request(method, f"http://auth{path}"))
        app.dependency_overrides[get_keycloak] = Keycloak
        return client.get("/v1/internal/users/u1/contact", headers=idp.headers("svc", "identity", azp=azp, roles=()))
    return _ask


def test_returns_only_email(ask):
    assert ask(user=USER).json() == {"email": "u1@example.test"}


@pytest.mark.parametrize("change", [{"emailVerified": False}, {"enabled": False}, {"email": None}])
def test_unusable_address_is_404(ask, change):
    assert ask(user={**USER, **change}).status_code == 404


def test_missing_user_and_keycloak_down(ask):
    assert ask(status=404).status_code == 404
    assert ask(status=500).status_code == 503


@pytest.mark.parametrize("azp", ["storefront", "agent-buyer", "svc-cart-order"])
def test_other_callers_are_refused(ask, azp):
    assert ask(user=USER, azp=azp).status_code == 403
