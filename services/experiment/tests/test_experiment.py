"""US-1.13: API thí nghiệm đọc đúng khai báo trong repo và kết quả của job phân tích."""

import json

import pytest
from ecom_common.testing import assert_openapi_committed
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    from experiment import main

    monkeypatch.setenv("RESULTS_DIR", str(tmp_path))
    main.experiments.cache_clear()
    main.running.cache_clear()
    return TestClient(main.app)


def test_assignments_match_local_library(client):
    from ecom_common.experiments import assignments, load_experiments

    items = client.get("/v1/assignments", params={"unit_id": "visitor-1", "surface": "storefront.search"}).json()["items"]
    assert [(i["experiment_id"], i["variant"]) for i in items] == assignments(
        load_experiments("configs/experiments"), {"anonymous_id": "visitor-1"}, "storefront.search")
    assert [i["experiment_id"] for i in items] == ["search-ranker-hybrid-v3"]


def test_results(client, tmp_path):
    url = "/v1/experiments/search-ranker-hybrid-v3/results"
    assert client.get(url).status_code == 404
    result = {"experiment_id": "search-ranker-hybrid-v3", "usable": False, "warnings": ["SRM"], "srm_p_value": 1e-9,
              "units": {"control": 1000, "treatment": 700}, "unit": "anonymous_id", "days": 1, "simulated": True,
              "generated_at": "2026-12-24T00:00:00Z", "metrics": []}
    (tmp_path / "search-ranker-hybrid-v3.json").write_text(json.dumps(result))
    body = client.get(url).json()
    assert body == result
    # US-1.13 AC1: người đọc gặp "không dùng được" trước mọi con số
    assert list(body)[:3] == ["experiment_id", "usable", "warnings"]
    assert client.get("/v1/experiments/../x/results").status_code == 404
    assert client.get("/v1/experiments/nope/results").status_code == 404


def test_ready_and_openapi(client):
    assert client.get("/ready").status_code == 200
    assert len(client.get("/v1/experiments").json()["items"]) == 5
    assert_openapi_committed(client.app, "experiment")
