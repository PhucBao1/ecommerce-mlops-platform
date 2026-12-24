"""Đồ dùng chung cho test tích hợp của service: Postgres thật (Testcontainers), token giả lập IdP."""

import time
from pathlib import Path
from types import SimpleNamespace


def start_postgres(alembic_ini: Path, image: str = "postgres:16-alpine"):
    """Trả (container, url) với schema dựng bằng chính migration của service; skip nếu không có Docker."""
    import pytest

    tc = pytest.importorskip("testcontainers.postgres")
    try:
        container = tc.PostgresContainer(image, driver="psycopg")
        container.start()
    except Exception as exc:
        pytest.skip(f"Không chạy được container Postgres: {exc}")
    url = container.get_connection_url()

    from alembic import command
    from alembic.config import Config

    config = Config(str(alembic_ini))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    return container, url


def truncate_all(engine, *, keep: tuple[str, ...] = ("alembic_version",)) -> None:
    from sqlalchemy import inspect, text

    tables = [t for t in inspect(engine).get_table_names() if t not in keep]
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


class FakeIdP:
    """Tự ký JWT RS256 như Keycloak. `override(app, audience)` gắn verifier của service vào khóa này."""

    issuer = "http://auth.localhost/realms/ecom"

    def __init__(self):
        from cryptography.hazmat.primitives.asymmetric import rsa

        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def override(self, app, audience: str) -> None:
        from ecom_common import auth

        client = SimpleNamespace(
            get_signing_key_from_jwt=lambda _: SimpleNamespace(key=self.key.public_key()))
        app.dependency_overrides[auth.get_verifier] = lambda: auth.JWTVerifier(
            self.issuer, audience, jwk_client=client)

    def headers(self, sub: str, audience: str, *, azp: str = "storefront", roles=("buyer",), **claims) -> dict:
        import jwt

        now = int(time.time())
        token = jwt.encode(
            {"iss": self.issuer, "aud": audience, "sub": sub, "azp": azp, "iat": now, "exp": now + 300,
             "realm_access": {"roles": list(roles)}, **claims},
            self.key, algorithm="RS256", headers={"kid": "test"})
        return {"Authorization": f"Bearer {token}"}


def assert_openapi_committed(app, name: str) -> None:
    """OpenAPI trong docs/reference/openapi khớp code. Cập nhật: chạy test với UPDATE_OPENAPI=1."""
    import json
    import os

    path = Path(__file__).resolve().parents[4] / f"docs/reference/openapi/{name}.json"
    current = json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"
    if os.getenv("UPDATE_OPENAPI"):
        path.write_text(current, encoding="utf-8")
    assert path.exists() and json.loads(path.read_text(encoding="utf-8")) == json.loads(current), (
        f"{path.name} lệch code — chạy lại test với UPDATE_OPENAPI=1 rồi `pnpm gen:api`")
