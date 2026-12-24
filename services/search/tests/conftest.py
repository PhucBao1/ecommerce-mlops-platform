"""Postgres có pgvector + schema từ migration; embedding giả (túi từ băm) để test không cần model."""

import hashlib
import re
from pathlib import Path

import numpy as np
import pytest
from ecom_common.testing import start_postgres, truncate_all

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from search.settings import get_settings

    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    monkeypatch.setenv("TERMS_FILE", str(ROOT / "configs/search/vi_en_terms.yaml"))
    monkeypatch.setenv("PUBLISH_EVENTS", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class FakeEmbedder:
    def _one(self, text):
        v = np.zeros(384)
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            v[int(hashlib.md5(word.rstrip("s").encode()).hexdigest(), 16) % 384] += 1
        return v / (np.linalg.norm(v) or 1)

    def query(self, text):
        return self._one(text)

    def passages(self, texts):
        return np.array([self._one(t) for t in texts])


class FakeRedis:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key] = value


@pytest.fixture(scope="session")
def database():
    from search.db import db
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini",
                                    image="pgvector/pgvector:0.8.0-pg16")
    db.engine = create_engine(url)
    yield db
    db.engine.dispose()
    container.stop()


@pytest.fixture
def client(database, monkeypatch):
    from fastapi.testclient import TestClient
    from search.main import app

    truncate_all(database.engine)
    embedder, redis = FakeEmbedder(), FakeRedis()
    for module in ("ranking", "indexer", "main"):
        monkeypatch.setattr(f"search.{module}.get_embedder", lambda: embedder)
    monkeypatch.setattr("search.routes._redis", lambda: redis)
    return TestClient(app)


@pytest.fixture
def index(client, database):
    from search.indexer import index_product

    def _index(*products):
        with database.factory() as s, s.begin():
            for p in products:
                index_product(p, s)

    return _index


def product(i, title, *, price=2000, brand="Acme", path=("Electronics", "Headphones"), version=1, **kw):
    return {"product_id": f"prd_{i}", "variant_id": f"var_{i}", "title": title, "brand": brand,
            "category_id": f"cat_{path[-1]}", "category_ids": [f"cat_{p}" for p in path], "category_path": list(path),
            "features": [], "attributes": {}, "price_cents": price, "thumbnail_url": None, "rating_avg": 4.0,
            "rating_count": 10, "status": "ACTIVE", "version": version, **kw}
