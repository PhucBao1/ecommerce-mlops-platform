import asyncio
from pathlib import Path

import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all


@pytest.fixture(scope="session")
def database():
    from notification.db import db
    from notification.settings import get_settings
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini")
    patch = pytest.MonkeyPatch()
    patch.setenv("NOTIFICATION_DATABASE_URL", url)  # luồng LISTEN tự mở kết nối
    get_settings.cache_clear()
    db.engine = create_engine(url)
    yield db
    db.engine.dispose()
    container.stop()
    patch.undo()


@pytest.fixture(scope="session")
def idp():
    return FakeIdP()


@pytest.fixture
def client(database, idp):
    from fastapi.testclient import TestClient
    from notification.main import app

    truncate_all(database.engine)
    idp.override(app, "notification")
    return TestClient(app)


@pytest.fixture
def as_user(idp):
    return lambda user="u1", **kw: idp.headers(user, "notification", **kw)


@pytest.fixture
def deliver(client, database):
    """Chạy event qua đúng `EventProcessor` của worker, kể cả khử trùng."""
    from ecom_events.consumer import HANDLERS, EventProcessor
    from notification import consumers  # noqa: F401

    def _deliver(event):
        found = next(h for h in HANDLERS if h.topic == event.topic)
        decoder = type("D", (), {"decode": staticmethod(lambda *_: event)})()
        return EventProcessor(found, decoder, None, session_factory=database.factory, backoff=()).process(event.topic, b"k", b"v")
    return _deliver


@pytest.fixture
def run_async():
    return lambda coro: asyncio.run(asyncio.wait_for(coro, 15))
