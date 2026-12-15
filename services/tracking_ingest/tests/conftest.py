import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "http://auth.localhost/realms/ecom"
IDP_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJWKClient:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=IDP_KEY.public_key())


def make_token(sub="u-1", azp="storefront", aud="tracking-ingest", **extra):
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": aud, "sub": sub, "azp": azp, "iat": now, "exp": now + 300,
              "email": f"{sub}@example.test", "name": "Nguyen Van A", **extra}
    return jwt.encode(claims, IDP_KEY, algorithm="RS256", headers={"kid": "k1"})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sent():
    """Kafka + Schema Registry giả; trả (producer giả, decoder) để đọc lại message đã gửi."""
    from ecom_events.consumer import Decoder
    from ecom_events.producer import EventProducer, SchemaIds
    from ecom_events.testing import FakeKafkaProducer, InMemorySchemaRegistry

    sr = InMemorySchemaRegistry()
    kafka = FakeKafkaProducer()
    return SimpleNamespace(
        kafka=kafka,
        producer=EventProducer(kafka, SchemaIds(sr, auto_register=True)),
        decode=lambda m: Decoder(sr).decode(m.topic, m.value),
    )


@pytest.fixture
def experiments():
    return []


@pytest.fixture
def client(sent, experiments):
    from ecom_common import auth
    from fastapi.testclient import TestClient
    from tracking_ingest import ingest
    from tracking_ingest.main import app

    app.dependency_overrides[auth.get_verifier] = lambda: auth.JWTVerifier(
        ISSUER, "tracking-ingest", jwk_client=FakeJWKClient()
    )
    app.dependency_overrides[ingest.get_producer] = lambda: sent.producer
    app.dependency_overrides[ingest.get_experiments] = lambda: tuple(experiments)
    yield TestClient(app)
    app.dependency_overrides.clear()
