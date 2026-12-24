"""US-0.10 AC1: agent nạp item_lookup + model embedding và `/ready` trả 200 (artifact giả)."""

import sys
from pathlib import Path

import pytest

main = pytest.importorskip("agent_api.main", reason="thiếu dependency của agent_api")

from fastapi.testclient import TestClient  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/scripts"))


def test_us_0_10_ac1_ready_with_artifacts(tmp_path, monkeypatch):
    import pandas as pd
    from agent_api.rag import RAGPipeline
    from make_fake_artifacts import make_embedding

    items = tmp_path / "item_lookup.parquet"
    pd.DataFrame({
        "product_id": ["p1", "p2"], "product_name": ["Fake phone", "Fake lamp"],
        "category_id": ["1", "2"], "category_name": ["Phone", "Lamp"],
        "brand_name": ["A", "B"], "price": [10.0, 20.0], "avg_item_sentiment": [0.5, 0.6],
    }).to_parquet(items)
    monkeypatch.delenv("VECTOR_STORE_BACKEND", raising=False)
    rag = RAGPipeline(data_path=str(items), model_name=str(make_embedding(tmp_path)))
    monkeypatch.setattr(main, "rag_pipeline", rag, raising=False)
    monkeypatch.setattr(main, "agent_graph", object(), raising=False)
    r = TestClient(main.app).get("/ready")
    assert r.status_code == 200, r.text
    assert r.json()["items"] == 2


def test_us_0_10_ac1_not_ready_before_startup(monkeypatch):
    monkeypatch.setattr(main, "rag_pipeline", None, raising=False)
    monkeypatch.setattr(main, "agent_graph", None, raising=False)
    r = TestClient(main.app).get("/ready")
    assert r.status_code == 503
    assert r.json()["reason"] == "rag,graph"
