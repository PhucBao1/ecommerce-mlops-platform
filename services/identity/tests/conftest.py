"""Postgres thật (Testcontainers) + schema dựng bằng chính migration Alembic.

ON CONFLICT là cú pháp Postgres → không dùng SQLite. Không có Docker thì skip.
"""

from pathlib import Path

import pytest
from identity_testkit import ISSUER, FakeJWKClient

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(autouse=True)
def _single_process_prometheus(monkeypatch):
    """Import feast (test service khác chạy cùng phiên pytest) đặt PROMETHEUS_MULTIPROC_DIR
    → /metrics của identity trả rỗng. Service này chạy một process, bỏ biến đó."""
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    monkeypatch.delenv("PROMETHEUS_MULTIPROCESS_DIR", raising=False)


@pytest.fixture(autouse=True)
def _mandate_secret(monkeypatch):
    from identity.settings import get_settings

    monkeypatch.setenv("MANDATE_SECRET", "chi-dung-trong-test")
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def pg_url():
    tc = pytest.importorskip("testcontainers.postgres")
    try:
        container = tc.PostgresContainer("postgres:16-alpine", driver="psycopg")
        container.start()
    except Exception as exc:  # không có Docker
        pytest.skip(f"Không chạy được container Postgres: {exc}")
    url = container.get_connection_url()

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    yield url
    container.stop()


@pytest.fixture
def session_factory(pg_url):
    from ecom_common.testing import truncate_all
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(pg_url)
    truncate_all(engine)
    yield sessionmaker(engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def client(session_factory, pg_url, monkeypatch):
    from ecom_common import auth
    from fastapi.testclient import TestClient
    from identity.db import get_engine, get_session
    from identity.main import app

    def _session():
        with session_factory() as s:
            yield s

    # /ready dùng engine của service, không qua dependency
    monkeypatch.setenv("IDENTITY_DATABASE_URL", pg_url)
    get_engine.cache_clear()
    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[auth.get_verifier] = lambda: auth.JWTVerifier(
        ISSUER, "identity", jwk_client=FakeJWKClient()
    )
    yield TestClient(app)
    app.dependency_overrides.clear()
