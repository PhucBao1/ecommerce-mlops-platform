"""Postgres thật + schema từ migration. Không có Docker thì skip."""

import json
from pathlib import Path

import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)


@pytest.fixture(scope="session")
def database():
    from catalog.db import db
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini")
    db.engine = create_engine(url)
    yield db
    db.engine.dispose()
    container.stop()


@pytest.fixture(scope="session")
def idp():
    return FakeIdP()


class FakeCache:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key] = value

    def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)


@pytest.fixture
def cache(monkeypatch):
    fake = FakeCache()
    monkeypatch.setattr("catalog.cache._client", lambda: fake)
    return fake


@pytest.fixture
def client(database, cache, idp):
    from catalog.main import app
    from fastapi.testclient import TestClient

    truncate_all(database.engine)
    idp.override(app, "catalog")
    return TestClient(app)


@pytest.fixture
def load(client, tmp_path):
    """Nạp sản phẩm qua đúng job import."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    from catalog.importer import run_import

    def _load(rows, **kw):
        path = tmp_path / "subset.parquet"
        pq.write_table(pa.Table.from_pylist(rows), path)
        return run_import(path, kw.get("max_rank"), kw.get("stock_out"))

    return _load


def row(i, *, price=1000, ratings=100, path=("Electronics", "Audio", "Headphones"), **kw):
    return {
        "parent_asin": f"B{i:03d}", "title": f"Acme Headphones {i}", "brand": "Acme", "store": "Acme Store",
        "category_path": list(path), "features": ["Noise cancelling", "40h battery", "USB-C"],
        "description": "Nice", "price_cents": price, "images": [f"https://img/{i}-0.jpg", f"https://img/{i}-1.jpg"],
        "details": json.dumps({"Color": "Black", "Date First Available": "June 3, 2015"}),
        "rating_avg": 4.4, "rating_count": ratings, "selected_rank": i, **kw,
    }
