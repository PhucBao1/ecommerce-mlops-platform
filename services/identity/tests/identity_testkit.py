"""Token giả cho test identity: khóa RSA tự sinh thay JWKS của Keycloak."""

import time
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "http://auth.localhost/realms/ecom"
IDP_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJWKClient:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=IDP_KEY.public_key())


def make_token(sub="u-1", azp="storefront", aud="identity", **extra):
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": aud, "sub": sub, "azp": azp, "iat": now, "exp": now + 300,
              "realm_access": {"roles": ["default-roles-ecom", "buyer"]},
              "email": f"{sub}@example.test", "name": "Nguyen Van A",
              "preferred_username": f"user-{sub}", **extra}
    return jwt.encode(claims, IDP_KEY, algorithm="RS256", headers={"kid": "k1"})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}
