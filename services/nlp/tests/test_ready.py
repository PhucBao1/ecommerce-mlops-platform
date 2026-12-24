"""US-0.10 AC1: nlp nạp model và `/ready` trả 200 (model giả, không kiểm chất lượng)."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/scripts"))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient
    from make_fake_artifacts import make_nlp

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("MODEL_PATH", str(make_nlp(tmp_path_factory.mktemp("fake"))))
        mp.setenv("REDIS_HOST", "127.0.0.1")
        mp.setenv("REDIS_PORT", "9")
        mp.delenv("NLP_API_KEY", raising=False)
        yield TestClient(importlib.import_module("nlp_api.phobert_api").app)


def test_us_0_10_ac1_ready(client):
    r = client.get("/ready")
    assert r.status_code == 200, r.text


def test_us_0_10_ac1_predict_returns_a_label_per_text(client):
    results = client.post("/predict", json={"texts": ["hàng rất tốt", ""]}).json()["results"]
    assert results[0]["sentiment"] in {"Negative", "Positive", "Neutral"}
    assert results[1]["note"] == "Empty input bypass"
