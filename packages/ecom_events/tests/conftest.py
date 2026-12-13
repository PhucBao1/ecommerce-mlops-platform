import pytest

from ecom_events.envelope import Actor, build_envelope
from ecom_events.producer import SchemaIds
from ecom_events.testing import InMemorySchemaRegistry

TOPIC = "track.page.viewed.v1"


@pytest.fixture
def make_envelope():
    def _make(page="/", **kw):
        return build_envelope(
            TOPIC,
            {"page": page, "referrer": None},
            producer="tracking-ingest",
            actor=Actor(type="user", id="u-1"),
            session_id=kw.pop("session_id", "s-1"),
            **kw,
        )

    return _make


@pytest.fixture
def sr():
    return InMemorySchemaRegistry()


@pytest.fixture
def schema_ids(sr):
    return SchemaIds(sr, auto_register=True)


@pytest.fixture(scope="session")
def pg_engine():
    """PostgreSQL thật (Testcontainers) — SKIP LOCKED và ON CONFLICT cần Postgres."""
    tc = pytest.importorskip("testcontainers.postgres")
    from sqlalchemy import create_engine

    from ecom_events.outbox import metadata

    try:
        container = tc.PostgresContainer("postgres:16-alpine", driver="psycopg")
        container.start()
    except Exception as exc:  # không có Docker
        pytest.skip(f"Không chạy được container Postgres: {exc}")
    engine = create_engine(container.get_connection_url())
    metadata.create_all(engine)
    yield engine
    engine.dispose()
    container.stop()


@pytest.fixture
def session_factory(pg_engine):
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    with pg_engine.begin() as conn:
        conn.execute(text("TRUNCATE outbox, processed_events RESTART IDENTITY"))
    return sessionmaker(pg_engine)
