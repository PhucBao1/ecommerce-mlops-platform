"""US-0.10 AC1: recsys nạp đủ artifact và `/ready` trả 200 (artifact giả, chỉ kiểm đường nạp)."""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

# Process riêng: loaders.py nạp artifact ngay lúc import, không nạp lại được trong cùng process
SCRIPT = """
from fastapi.testclient import TestClient
from recsys_api.main import app
from recsys_api import inference_faiss

# Không cần Redis: bỏ cache ứng viên, phần còn lại (tower, FAISS, rerank) chạy thật
inference_faiss.get_cached_candidates = lambda user: None
inference_faiss.cache_candidates = lambda user, items: None

client = TestClient(app)
r = client.get("/ready")
print(r.status_code, r.json())
assert r.status_code == {expected}, r.json()
if r.status_code == 200:
    assert r.json()["num_items"] == 40
    recs = inference_faiss.recommend("1000", top_k=5)["recommendations"]
    assert len(recs) == 5, recs
"""


def _run(base: Path, expected: int) -> subprocess.CompletedProcess:
    import os

    env = {
        **os.environ,
        "RECSYS_BASE_DIR": str(base),
        "PYTHONPATH": ":".join(str(REPO / p) for p in (
            "services/recsys/src", "ml/recsys/src", "packages/ecom_common/src")),
        "MLFLOW_TRACKING_URI": "http://127.0.0.1:9",
        "REDIS_HOST": "127.0.0.1", "REDIS_PORT": "9", "REDIS_PASSWORD": "",
        "KAFKA_BOOTSTRAP_SERVERS": "127.0.0.1:9",
        "OTEL_SDK_DISABLED": "true",
        "VECTOR_STORE_BACKEND": "faiss",
    }
    return subprocess.run([sys.executable, "-c", SCRIPT.format(expected=expected)],
                          cwd=REPO, env=env, capture_output=True, text=True, timeout=180)


def test_us_0_10_ac1_ready_with_artifacts(tmp_path):
    made = subprocess.run(
        [sys.executable, "tools/scripts/make_fake_artifacts.py", "recsys", "--out", str(tmp_path)],
        cwd=REPO, env={**__import__("os").environ, "PYTHONPATH": str(REPO / "services/recsys/src")},
        capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    assert (tmp_path / "artifacts/recsys_models/FAKE_ARTIFACTS").exists()
    result = _run(tmp_path, 200)
    assert result.returncode == 0, result.stdout + result.stderr


def test_us_0_10_ac1_not_ready_without_artifacts(tmp_path):
    result = _run(tmp_path, 503)
    assert result.returncode == 0, result.stdout + result.stderr
