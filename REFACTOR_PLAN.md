# Kế hoạch tái cấu trúc — ecommerce-mlops-platform

> **Cuối lát 2:** `services/recsys`, `streamlit_app`, `stream_producer`, `stream_consumer` đã gỡ. Các mục GĐ3 về những thư mục đó không còn việc phải làm.

> Ngày lập: 12/12/2026
> Trạng thái: **Bản nháp — chưa thực hiện**
> Nguyên tắc: mỗi giai đoạn = 1 PR riêng, test và build phải xanh trước khi sang giai đoạn sau. Không push thẳng lên `main` vì `docker_build.yml` sẽ tự deploy xuống EC2.

---

## Mục lục

1. [Mục tiêu và phạm vi](#1-mục-tiêu-và-phạm-vi)
2. [Hiện trạng — các vấn đề đã phát hiện](#2-hiện-trạng--các-vấn-đề-đã-phát-hiện)
3. [Cấu trúc đích](#3-cấu-trúc-đích)
4. [Bảng ánh xạ đường dẫn cũ → mới](#4-bảng-ánh-xạ-đường-dẫn-cũ--mới)
5. [Kế hoạch theo giai đoạn](#5-kế-hoạch-theo-giai-đoạn)
6. [Danh sách nơi tham chiếu đường dẫn cần sửa](#6-danh-sách-nơi-tham-chiếu-đường-dẫn-cần-sửa)
7. [Chiến lược kiểm thử và xác minh](#7-chiến-lược-kiểm-thử-và-xác-minh)
8. [Rủi ro và cách giảm thiểu](#8-rủi-ro-và-cách-giảm-thiểu)
9. [Kế hoạch rollback](#9-kế-hoạch-rollback)
10. [Các quyết định cần chốt trước khi làm](#10-các-quyết-định-cần-chốt-trước-khi-làm)
11. [Checklist tổng](#11-checklist-tổng)

---

## 1. Mục tiêu và phạm vi

### Mục tiêu
- **Dễ điều hướng:** người mới nhìn thư mục gốc là biết code nằm đâu, deploy nằm đâu.
- **Service độc lập:** mỗi service có code + Dockerfile + dependencies + tests riêng → image nhỏ hơn, CI chỉ build/test phần bị sửa.
- **Bỏ trùng lặp:** logging, tracing, cache Redis, Kafka producer, config dùng chung một package.
- **File nhỏ, một trách nhiệm:** không file nào > ~500 dòng (trừ dữ liệu).
- **Repo gọn:** không commit file sinh ra (report HTML, GIF lớn).
- **CI có tác dụng thật:** lint thật (ruff), test theo service, build theo path.

### Không nằm trong phạm vi (để sau)
- Thay đổi logic model / thuật toán (Two-Tower, SASRec, LTR, RAG…).
- Đổi stack (Airflow, Feast, Iceberg, vLLM…).
- Viết lại Streamlit app (chỉ tách file).
- Di chuyển sang Kubernetes hoàn toàn.

> **Quy tắc vàng:** refactor = đổi cấu trúc, **không đổi hành vi**. Mọi PR refactor không được kèm thay đổi logic. Nếu thấy bug, ghi lại vào mục "Bug phát hiện" và sửa trong PR riêng.

---

## 2. Hiện trạng — các vấn đề đã phát hiện

### 2.1. Thư mục gốc lộn xộn
| Vấn đề | Chi tiết |
|---|---|
| 5 file compose ở gốc | `docker-compose.app.yml`, `.batch_dev.yml`, `.batch_prod.yml`, `.infra.yml`, `.monitor.yml` |
| Script loadtest ở gốc | `loadtest_agent.py`, `loadtest_recsys.py` |
| `Makefile` rỗng | 0 byte |
| Dockerfile ở 4 kiểu vị trí | `docker/`, `spark/Dockerfile.spark`, `src/serving/*/Dockerfile`, `src/data_pipeline/streaming/*/Dockerfile` |

### 2.2. Bug đường dẫn đang tồn tại (phát hiện khi rà)
- [ ] `docker-compose.batch_prod.yml` dùng `dockerfile: Dockerfile.airflow` (ở gốc) nhưng file thật nằm ở `docker/Dockerfile.airflow`.
- [ ] `airflow/dags/ecommerce_pipeline.py` chạy `src/crawler/spiders/tiki_crawl.py` — file này **không tồn tại** (chỉ có `spiders/main.py`).

→ Sửa 2 lỗi này **trước** (Giai đoạn 0), để không lẫn với lỗi do refactor gây ra.

### 2.3. Dependencies chồng chéo
- `pyproject.toml`: `dependencies = []`, package tên `ecommerce-pipeline` nhưng `include = ["src*"]` → import theo kiểu `from src.serving...` (dùng `src` làm tên package — anti-pattern).
- `requirements.txt` gốc gom torch, pyspark, feast, mlflow, evidently, great-expectations… → CI cài hết chỉ để chạy test → chậm, dễ vỡ.
- Mỗi service lại có `requirements.txt` riêng, không pin version, không lock.
- `src/feature_store/requirements.txt` rỗng.

### 2.4. Code trùng lặp / file thừa
| Nhóm | File |
|---|---|
| Cache Redis (3 bản) | `agent_api/cache.py`, `recsys_api/cache.py`, `streaming/consumer/cache.py` |
| Reranker trùng tên, khác chức năng | `agent_api/reranker.py` (cross-encoder RAG), `recsys_api/reranker.py` (LTR/ensemble) |
| Setup OTel + JSON log viết lại | `recsys_api/main.py` (inline), `agent_api/tracing.py` |
| Retrieval/inference recsys phân mảnh (7 file) | `inference.py`, `inference_faiss.py`, `inference_onnx.py`, `retrieval.py`, `vector_store.py`, `faiss_loader.py`, `vector_search.py` (rỗng) |
| Retrieval trùng giữa training và serving | `ml_models/recsys/retrieval/*` vs `serving/recsys_api/*` |
| Evaluate trùng + sai chính tả | `training/evalute.py` vs `evaluation/evaluate.py` |
| File lạc chỗ | `ml_models/recsys/train_model.py`, `export_onnx.py` nằm ngoài `training/` |
| Metrics Prometheus | `streaming/consumer/metrics.py`, `streaming/producer/metrics.py` |

**File rỗng cần xóa:**
- `src/serving/recsys_api/vector_search.py`
- `src/ml_models/recsys/retrieval/faiss_utils.py`
- `src/ml_models/config.yaml`
- `src/feature_store/requirements.txt`
- `terraform/phase1/main.tf` (kiểm tra lại: có thể giữ làm entrypoint, nhưng nên có nội dung hoặc xóa)

**Thiếu `__init__.py`:** `data_pipeline/quality/`, `transformations/`, `utils/`, `writers/`, `streaming/`, `streaming/consumer/`, `streaming/producer/`, `ml_models/`, `ml_models/recsys/**`, `feature_store/`, `serving/`, `serving/nlp_api/`.

**Tên file không theo PEP 8:** `streaming/producer/CommentRequest.py`.

### 2.5. File quá lớn
| File | Kích thước | Hướng tách |
|---|---|---|
| `src/crawler/spiders/main.py` | 47 KB | spiders / parsers / items / pipelines / settings |
| `src/serving/streamlit_app/app.py` | 38 KB | `pages/`, `components/`, `api_client.py` |
| `src/serving/agent_api/graph.py` | 37 KB | `state.py`, `nodes/`, `routing.py`, `builder.py` |
| `src/serving/agent_api/eval/eval_dataset.py` | 32 KB | chuyển dữ liệu sang `.jsonl`/`.yaml` |
| `src/serving/agent_api/main.py` | 21 KB | `api/routes_*.py`, `lifespan.py`, `schemas.py`, `deps.py` |
| `src/serving/recsys_api/main.py` | 20 KB | như trên |
| `src/ml_models/recsys/training/train_ltr.py` | 21 KB | features / dataset / train / evaluate |
| `src/serving/recsys_api/reranker.py` | 19 KB | `ranking/ltr.py`, `ranking/ensemble.py` |
| `src/serving/agent_api/rag.py` | 18 KB | `rag/retriever.py`, `rag/pipeline.py` |

### 2.6. Code không thuộc runtime nằm trong service
- `agent_api/eval/` (RAGAS, DeepEval) bị đóng vào image production (`COPY src/ src/`).
- Dockerfile copy cả `src/` → image recsys chứa luôn crawler, agent, spark jobs.

### 2.7. Repo phình
| File | Kích thước |
|---|---|
| `monitoring/evidently/reports/drift_report.html` | ~5 MB |
| `artifacts/loadtest/*.html` | ~1.8 MB |
| `docs/image/recsys_demo.gif` | ~9 MB |
| `docs/image/agent_demo.gif` | ~3.3 MB |
| `docs/image/Recsys-overall.svg` | ~1.2 MB |
| `.git` pack | ~20 MB |

### 2.8. Cấu hình phân tán
- `.env.example`, `config/dev.env`, `config/staging.env`, `.env.aws` (dùng trong CI deploy).
- `dbt_project/.dbt/profiles.yml` nằm trong repo.
- `os.getenv(...)` rải rác khắp code, không có lớp config tập trung, không validate.
- `monitoring/prometheus.yml` ở ngoài, `monitoring/prometheus/rules.yml` ở trong.

### 2.9. CI yếu
- `flake8 --select=E9,F63,F7,F82` chỉ bắt lỗi cú pháp → gần như không lint.
- 1 job chạy tất cả test, cài tất cả dependencies (torch + pyspark + Java).
- `docker_build.yml` build cả 5 image mỗi lần push `main`, không lọc theo path.
- Tests nằm phẳng trong `tests/`, không gắn với service.

---

## 3. Cấu trúc đích

```txt
ecommerce-mlops-platform/
├── packages/
│   └── ecom_common/                    # thư viện nội bộ dùng chung
│       ├── pyproject.toml
│       └── src/ecom_common/
│           ├── __init__.py
│           ├── config.py               # BaseSettings (pydantic-settings)
│           ├── logging.py              # JSON logger
│           ├── tracing.py              # OTel setup
│           ├── metrics.py              # helper Prometheus
│           ├── redis_client.py         # factory + cache 2 tầng
│           └── kafka.py                # producer/consumer + Avro helper
│
├── services/
│   ├── recsys_api/
│   │   ├── pyproject.toml
│   │   ├── Dockerfile
│   │   ├── Dockerfile.gpu
│   │   ├── src/recsys_api/
│   │   │   ├── main.py                 # chỉ tạo app + include router
│   │   │   ├── lifespan.py             # load model, FAISS, Feast
│   │   │   ├── settings.py
│   │   │   ├── api/                    # routes_recommend.py, routes_health.py, schemas.py
│   │   │   ├── retrieval/              # faiss.py, vector_store.py, candidate_cache.py
│   │   │   ├── ranking/                # ltr.py, ensemble.py, onnx_model.py
│   │   │   ├── features/               # feast_client.py, loaders.py
│   │   │   ├── events.py               # kafka_producer
│   │   │   └── mcp_server.py
│   │   └── tests/
│   ├── agent_api/
│   │   ├── pyproject.toml
│   │   ├── Dockerfile
│   │   ├── entrypoint.sh
│   │   ├── src/agent_api/
│   │   │   ├── main.py
│   │   │   ├── lifespan.py
│   │   │   ├── settings.py
│   │   │   ├── api/
│   │   │   ├── graph/                  # state.py, nodes/, routing.py, builder.py
│   │   │   ├── rag/                    # pipeline.py, retriever.py, reranker.py, chunker.py, indexer.py
│   │   │   ├── ingestion/
│   │   │   ├── tools/
│   │   │   ├── safety/                 # guardrails.py, policy_engine.py, security.py, cost_guard.py
│   │   │   ├── memory.py
│   │   │   ├── semantic_cache.py
│   │   │   └── prompts/                # registry.py + system_v1.txt
│   │   └── tests/
│   ├── nlp_api/
│   ├── stream_producer/
│   ├── stream_consumer/
│   └── streamlit_app/                  # pages/, components/, api_client.py
│
├── pipelines/
│   ├── crawler/                        # Scrapy: spiders/, parsers/, items.py, pipelines.py, settings.py
│   ├── spark_jobs/
│   │   ├── Dockerfile
│   │   ├── conf/spark-defaults.conf
│   │   ├── src/spark_jobs/  (session.py, jobs/, transformations/, writers/, quality/)
│   │   └── tests/
│   ├── dbt/                            # dbt_project hiện tại
│   └── airflow/
│       ├── Dockerfile
│       └── dags/
│
├── ml/
│   ├── recsys/
│   │   ├── pyproject.toml
│   │   └── src/recsys/  (data/, datasets/, models/, training/, evaluation/, export/, retrieval/)
│   ├── nlp/                            # train_phobert.py + export ONNX
│   ├── feature_store/                  # feature_repo Feast
│   └── agent_eval/                     # ragas_eval.py, deepeval_eval.py, datasets/*.jsonl
│
├── deploy/
│   ├── compose/
│   │   ├── infra.yml
│   │   ├── app.yml
│   │   ├── batch.dev.yml
│   │   ├── batch.prod.yml
│   │   └── monitor.yml
│   ├── k8s/
│   ├── terraform/
│   │   ├── core/                       # = phase1 (VPC, EC2, ECR, RDS, IAM, OIDC)
│   │   └── gpu_llm/                    # = phase2 (vLLM GPU spot)
│   └── nginx/
│
├── monitoring/
│   ├── prometheus/  (prometheus.yml, rules.yml)
│   ├── grafana/
│   ├── alertmanager/
│   └── evidently/                      # code; reports/ bị gitignore
│
├── tools/
│   ├── loadtest/  (agent.py, recsys.py)
│   └── scripts/   (generate_fake_data.py, crawl_tiki_policies.py, deploy_ec2.sh, ssm.sh…)
│
├── configs/
│   ├── env/  (dev.env, staging.env, .env.example)
│   └── policies/input_rules.yaml
│
├── artifacts/                          # chỉ file .dvc; nội dung thật trong DVC remote
├── tests/
│   └── integration/                    # test xuyên service (compose up rồi gọi API)
├── docs/
│   ├── architecture.md
│   ├── adr/                            # Architecture Decision Records
│   └── image/
├── .github/workflows/
├── Makefile
├── pyproject.toml                      # workspace root: ruff, mypy, pytest chung
└── uv.lock
```

### Nguyên tắc của cấu trúc
1. **`src` layout cho từng package** (`services/x/src/x/`) → không import nhầm code chưa cài, import tên có nghĩa (`from recsys_api.ranking import ...`).
2. **Service chỉ phụ thuộc `ecom_common`**, không import chéo service khác. Nếu 2 service cần chung code → đưa vào `ecom_common`.
3. **`ml/` là code training (offline)**, `services/` là code serving (online). Serving chỉ dùng **artifact** (model file, FAISS index) do `ml/` sinh ra, không import code training. Ngoại lệ: định nghĩa kiến trúc model (`two_tower.py`…) nếu serving cần load `.pt` → đưa vào `ml/recsys` và cho `recsys_api` phụ thuộc package `recsys` (chỉ phần `models/`), hoặc chuyển hẳn sang ONNX để bỏ phụ thuộc.
4. **Dockerfile nằm cạnh service**, build context = thư mục gốc (để copy được `packages/ecom_common`), nhưng chỉ `COPY` đúng thứ cần.

---

## 4. Bảng ánh xạ đường dẫn cũ → mới

### Code
| Cũ | Mới |
|---|---|
| `src/serving/recsys_api/main.py` | `services/recsys_api/src/recsys_api/main.py` (+ tách `api/`, `lifespan.py`) |
| `src/serving/recsys_api/inference*.py`, `retrieval.py`, `vector_store.py`, `faiss_loader.py`, `candidate_cache.py` | `services/recsys_api/src/recsys_api/retrieval/` |
| `src/serving/recsys_api/reranker.py`, `model.py`, `inference_onnx.py` | `services/recsys_api/src/recsys_api/ranking/` |
| `src/serving/recsys_api/loaders.py` | `services/recsys_api/src/recsys_api/features/loaders.py` |
| `src/serving/recsys_api/kafka_producer.py` | `services/recsys_api/src/recsys_api/events.py` (dùng `ecom_common.kafka`) |
| `src/serving/recsys_api/cache.py` | `ecom_common/redis_client.py` |
| `src/serving/agent_api/graph.py` | `services/agent_api/src/agent_api/graph/` |
| `src/serving/agent_api/rag.py`, `reranker.py`, `chunker.py`, `indexer.py` | `services/agent_api/src/agent_api/rag/` |
| `src/serving/agent_api/guardrails.py`, `policy_engine.py`, `security.py`, `cost_guard.py` | `services/agent_api/src/agent_api/safety/` |
| `src/serving/agent_api/tracing.py` | `ecom_common/tracing.py` |
| `src/serving/agent_api/cache.py` | `services/agent_api/src/agent_api/semantic_cache.py` |
| `src/serving/agent_api/prompt_registry.py`, `prompts/` | `services/agent_api/src/agent_api/prompts/` |
| `src/serving/agent_api/eval/` | `ml/agent_eval/` |
| `src/serving/nlp_api/` | `services/nlp_api/` |
| `src/serving/streamlit_app/` | `services/streamlit_app/` |
| `src/data_pipeline/streaming/producer/` | `services/stream_producer/` |
| `src/data_pipeline/streaming/consumer/` | `services/stream_consumer/` |
| `src/data_pipeline/streaming/schemas/*.avsc` | `packages/ecom_common/src/ecom_common/schemas/` |
| `src/data_pipeline/streaming/feedback_processor.py`, `prediction_consumer.py` | `services/stream_consumer/` (xác nhận đang được dùng ở đâu) |
| `src/data_pipeline/{jobs,quality,transformations,writers,utils,spark}/` | `pipelines/spark_jobs/src/spark_jobs/` |
| `src/crawler/` | `pipelines/crawler/` |
| `src/feature_store/` | `ml/feature_store/` |
| `src/ml_models/recsys/` | `ml/recsys/src/recsys/` |
| `src/ml_models/recsys/train_model.py` | `ml/recsys/src/recsys/training/train_two_tower.py` |
| `src/ml_models/recsys/export_onnx.py` | `ml/recsys/src/recsys/export/onnx.py` |
| `src/ml_models/recsys/training/evalute.py` | gộp vào `evaluation/evaluate.py` |
| `src/ml_models/nlp/` | `ml/nlp/` |

### Hạ tầng / khác
| Cũ | Mới |
|---|---|
| `docker-compose.*.yml` | `deploy/compose/*.yml` |
| `docker/Dockerfile.agent_api`, `entrypoint.agent_api.sh` | `services/agent_api/Dockerfile`, `entrypoint.sh` |
| `docker/Dockerfile.airflow` | `pipelines/airflow/Dockerfile` |
| `docker/Dockerfile.dbt` | `pipelines/dbt/Dockerfile` |
| `docker/Dockerfile.crawler` | `pipelines/crawler/Dockerfile` |
| `spark/` | `pipelines/spark_jobs/` (Dockerfile, conf, entrypoint, requirements) |
| `airflow/dags/` | `pipelines/airflow/dags/` |
| `dbt_project/` | `pipelines/dbt/` |
| `k8s/`, `nginx/` | `deploy/k8s/`, `deploy/nginx/` |
| `terraform/phase1`, `phase2` | `deploy/terraform/core`, `gpu_llm` |
| `monitoring/prometheus.yml` | `monitoring/prometheus/prometheus.yml` |
| `loadtest_*.py` | `tools/loadtest/` |
| `scripts/` | `tools/scripts/` |
| `config/` | `configs/` |
| `tests/test_*.py` | `services/*/tests/`, `pipelines/spark_jobs/tests/`, `ml/recsys/tests/` (xem bảng dưới) |

### Phân bổ test
| Test hiện tại | Chuyển về |
|---|---|
| `test_agent_security.py`, `test_cost_guard.py`, `test_llm_resilience.py`, `test_memory_checkpointer.py`, `test_reranker.py`, `test_tool_args.py` | `services/agent_api/tests/` |
| `test_iceberg_writer.py`, `test_spark_jobs.py` + `conftest.py` (fixture Spark) | `pipelines/spark_jobs/tests/` |
| `test_recsys_metrics.py` | `ml/recsys/tests/` (hoặc `services/recsys_api/tests/` — kiểm tra nó import gì) |
| `test_stream_metrics.py` | `services/stream_consumer/tests/` |

> ⚠️ Kiểm tra `test_reranker.py` đang test reranker nào (agent hay recsys) trước khi chuyển.

---

## 5. Kế hoạch theo giai đoạn

### Giai đoạn 0 — Chuẩn bị & dọn dẹp an toàn
**Mục tiêu:** có mốc so sánh, sửa bug sẵn có, dọn rác. Không di chuyển code.
**Ước lượng:** 0.5–1 ngày · **Rủi ro:** thấp

- [x] Tạo nhánh `slice-0/<việc>` từ `dev` (mỗi giai đoạn một nhánh, PR vào `dev`).
- [ ] Ghi baseline (một phần):
  - [x] `pytest tests/ -v > baseline_tests.txt` (lưu danh sách pass/skip/fail) — 13/12/2026: **62 passed, 5 skipped** (5 test Iceberg skip khi thiếu `ICEBERG_JAR`). Chạy local cần `JAVA_HOME` Java 17, Redis Stack, và `PYSPARK_PYTHON` trỏ vào venv 3.10 (Spark 3.4 worker lỗi với Python 3.13).
  - [x] ~~Build image + golden output `/health`, `/recommend`, `/chat/stream`, `/predict`~~ — bỏ (13/12/2026): cần model qua DVC (MinIO local) và cả stack compose, còn hành vi recsys/agent sẽ đổi ở lát 1–2. Thay bằng smoke test `/ready` sau mỗi bước GĐ2 (`docs/design/repo-restructure.md` mục 5) + 62 test baseline.
  - [x] Ghi thời gian chạy CI hiện tại — run trên `dev` 13/12/2026 đỏ ở bước flake8 (F824 `reranker.py`) sau ~3m38s, pytest chưa chạy; đã sửa trong PR GĐ0.
- [x] Sửa bug: `Dockerfile.airflow` path trong `docker-compose.batch_prod.yml` (và kiểm tra `batch_dev.yml`).
- [x] Sửa bug: `tiki_crawl.py` trong DAG `ecommerce_pipeline.py` — khối này nằm trong chuỗi (không chạy) và Tiki đã bỏ theo ADR-0012 → gỡ hẳn.
- [x] Xóa các file rỗng (mục 2.4).
- [x] ~~Gộp `training/evalute.py` vào `evaluation/evaluate.py`~~ — không trùng (metric trên logits vs script offline) → dời thành `evaluation/logit_metrics.py`.
- [x] Đổi tên `CommentRequest.py` → `comment_request.py`.
- [x] Thêm `__init__.py` còn thiếu (trừ `feature_store/feature_repo`, `streamlit_app`).
- [x] `.gitignore`: thêm `artifacts/loadtest/`, `monitoring/evidently/reports/`, `*.html` trong các thư mục report; `git rm --cached` các file đó.
- [ ] Quyết định về GIF/ảnh lớn (xem mục 10) — **hoãn**, chưa chốt.
- [x] Viết `Makefile` tối thiểu (dùng đường dẫn hiện tại; sẽ cập nhật ở GĐ 2):
  ```make
  test:        ## chạy unit test
  lint:        ## ruff check
  fmt:         ## ruff format
  up-infra:    ## compose infra
  up-app:      ## compose app
  up-monitor:  ## compose monitor
  build:       ## build 1 service: make build SERVICE=recsys-api
  down:
  ```
- [x] Thêm `ruff` vào `.pre-commit-config.yaml` (chỉ ở chế độ báo, chưa chặn).

**Điều kiện hoàn thành:** test giống baseline, compose build OK, 2 bug đã sửa.

---

### Giai đoạn 1 — Package dùng chung `ecom_common`
**Mục tiêu:** loại bỏ code trùng lặp trước khi di chuyển (di chuyển ít file hơn, ít conflict hơn).
**Ước lượng:** 1–2 ngày · **Rủi ro:** trung bình

- [x] Tạo `packages/ecom_common/` với `pyproject.toml` — dependency lõi `pydantic`, `pydantic-settings`; phần còn lại là extra (`logging`, `tracing`, `redis`, `kafka`). Image cài bằng `pip install --no-deps` để không lệch pin của service; service pin `pydantic-settings==2.1.0` (đã kiểm resolve với pin `pydantic` từng service).
- [x] `config.py`: `CommonSettings` — Redis host/port/password, Kafka bootstrap, OTel endpoint, log level, env. Đọc lại env mỗi lần `get_settings()`; `REDIS_PASSWORD=""` → không mật khẩu.
- [x] `logging.py`: `setup_json_logging(level=None)` — giữ nguyên format JSON cũ; level từ `LOG_LEVEL`.
- [x] `tracing.py`: `setup_tracing(service_name, app=None)` + `shutdown_tracing()`. recsys_api trước đây không đặt `service.name` (span hiện `unknown_service` trên Jaeger) — giờ là `recsys-api`.
- [x] `redis_client.py`: `get_redis()` / `get_async_redis()` (db, timeout). ~~Cache 2 tầng~~ — chưa có chỗ dùng chung, để khi cần.
- [x] `kafka.py`: `build_producer`, `flush_producer`, `flush_on_exit`. ~~Avro serializer, chuyển `.avsc`~~ — dời file thuộc GĐ2; Avro chỉ producer dùng → xét lại khi làm `ecom_events` (events-and-outbox).
- [x] `auth.py`: khung `Principal` + `current_principal`/`require_*` (raise `NotImplementedError` tới khi identity xong — repo-restructure 4.3).
- [x] Unit test `ecom_common`: 21 test, coverage 100%.
- [x] Thay trong `recsys_api`, `agent_api`, `stream_consumer`, `stream_producer` — mỗi service 1 commit. Bỏ mặc định `REDIS_PASSWORD="123"` của agent khi biến không đặt.
- [ ] So sánh log và trace trước/sau: đã kiểm format log JSON và `service.name` khi import app; **chưa** chạy stack thật để xem trace trên Jaeger (làm cùng smoke `/ready` ở GĐ2).
- Chưa đụng: `nlp_api` (Redis rate-limit riêng), logging của stream consumer/producer (format khác, đổi sẽ đổi log), DLQ producer trong `stream.py` — gom ở GĐ3 khi tách file.

> Lưu ý: `agent_api/cache.py` là **semantic cache** (embedding) — khác bản chất cache key-value → giữ trong agent_api, chỉ dùng chung Redis client.

**Điều kiện hoàn thành:** không còn đoạn setup OTel/logging/Redis bị lặp trong 4 service; test khớp baseline (golden output đã thay bằng smoke `/ready` — xem GĐ0).

---

### Giai đoạn 2 — Di chuyển thư mục (big move)
**Mục tiêu:** đưa file về cấu trúc đích, **chưa tách file lớn**.
**Ước lượng:** 2–3 ngày · **Rủi ro:** cao (nhiều chỗ tham chiếu đường dẫn)

**Cách làm:**
1. Chỉ dùng `git mv` (giữ lịch sử, `git log --follow` vẫn chạy).
2. Commit di chuyển **tách riêng** khỏi commit sửa import → reviewer dễ đọc diff.
3. Làm theo thứ tự ít phụ thuộc → nhiều phụ thuộc:
   1. [x] `tools/` (loadtest, scripts) — không ai import
   2. [x] `deploy/` (k8s, nginx, terraform, compose) — sửa path trong compose
   3. [x] `monitoring/` sắp xếp lại
   4. [x] `configs/`
   5. [x] `pipelines/dbt`, `pipelines/airflow` (~~`pipelines/crawler`~~ — đã gỡ cùng Tiki)
   6. [x] `pipelines/spark_jobs` + test Spark
   7. [x] `ml/` (recsys, nlp, feature_store, agent_eval)
   8. [x] `services/stream_producer`, `stream_consumer`
   9. [x] `services/nlp_api`
   10. [x] `services/recsys_api`
   11. [x] `services/agent_api`
   12. [x] `services/streamlit_app`
   > Thực tế làm trong **một** PR bằng `scripts/big_move.py`: 1 commit chỉ `git mv`, 1 commit sửa import tự động, các commit sau sửa tay — xem mục "Kết quả" bên dưới.
4. Sau mỗi bước: sửa import, `make test`, `docker compose build <service>`.

**Đổi import (dùng script, không sửa tay):**
```bash
# ví dụ
grep -rl "src.serving.recsys_api" --include=*.py . \
  | xargs sed -i 's/src\.serving\.recsys_api/recsys_api/g'
```
Sau đó chạy `ruff check --select F401,F811,E402` + `python -c "import recsys_api.main"` để bắt import hỏng.

**Cập nhật mọi tham chiếu đường dẫn** — xem đầy đủ ở [mục 6](#6-danh-sách-nơi-tham-chiếu-đường-dẫn-cần-sửa).

**Dockerfile mẫu sau khi di chuyển (recsys_api):**
```dockerfile
FROM python:3.10-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential gettext-base \
    && rm -rf /var/lib/apt/lists/*

# 1) cài package chung
COPY packages/ecom_common /tmp/ecom_common
RUN pip install --no-cache-dir /tmp/ecom_common

# 2) cài dependencies service (layer cache)
COPY services/recsys_api/pyproject.toml /app/
RUN pip install --no-cache-dir .   # hoặc uv pip install từ lock

# 3) chỉ copy code của service + feature repo cần thiết
COPY services/recsys_api/src /app/src
COPY ml/feature_store/feature_repo /app/feature_repo
COPY artifacts/recsys_models /app/artifacts/recsys_models

RUN useradd --no-create-home --system --uid 1001 app && chown -R app:app /app
USER app
EXPOSE 8001
CMD ["sh", "-c", "envsubst < /app/feature_repo/feature_store.yaml > /tmp/fs.yaml && mv /tmp/fs.yaml /app/feature_repo/feature_store.yaml && exec uvicorn recsys_api.main:app --host 0.0.0.0 --port 8001"]
```
→ Nhớ cập nhật `.dockerignore` cho phù hợp.

**Điều kiện hoàn thành:** thư mục `src/` cũ không còn; test + golden output khớp; image mỗi service **nhỏ hơn hoặc bằng** baseline.

#### Đối chiếu và chạy thử (13/12/2026, trên nhánh GĐ1)
Script `scripts/big_move.py` (ánh xạ ở dạng dữ liệu; `--apply` dời bằng `git mv` + sửa import/đường dẫn; `--check` liệt kê chỗ còn sót). Chạy thử trên nhánh nháp: dời toàn bộ, sửa 95 file, **83 test pass / 5 skip — khớp baseline**; `recsys_api.main`, `agent_api.main`, `stream_producer.main` import được bằng tên mới.

**Bảng ánh xạ mục 4 đã lệch so với code — script dùng bản sửa sau:**
| Mục 4 ghi | Thực tế / script làm |
|---|---|
| `services/recsys_api/`, `agent_api/`, `nlp_api/` | `services/recsys/`, `agent/`, `nlp/` theo repo-restructure 4.1 + GLOSSARY; **package Python giữ** `recsys_api`, `agent_api`, `nlp_api` (tránh trùng package `recsys` ở `ml/`, import đổi ít nhất) |
| Chia `retrieval/`, `ranking/`, `features/`, `safety/`, `rag/` ngay | Dời **phẳng**; chia thư mục con làm ở GĐ3 cùng lúc tách file (mỗi PR một loại thay đổi) |
| `recsys_api/cache.py` → `ecom_common` | Giữ trong `recsys_api` (đã gọi `ecom_common.redis_client` từ GĐ1) |
| `agent_api/tracing.py` → `ecom_common` | Giữ trong `agent_api` — còn metric Prometheus + `LLMSpan` của agent; setup OTel đã ở `ecom_common` |
| `training/evalute.py` → gộp | Đã thành `evaluation/logit_metrics.py` ở GĐ0 |
| `src/crawler/` → `pipelines/crawler/` | **Không dời — gỡ ở PR riêng trước GĐ2** cùng `Dockerfile.crawler`, `crawl_tiki_policies.py`, `extract_policy_links.py`, `deploy_ec2.sh` (repo-restructure 4.2 #3, #7) |
| `scripts/` → `tools/scripts/` | `scripts/check_docs.py` (và `big_move.py` tới khi xong) ở lại `scripts/` theo repo-restructure 4.1 |
| `test_reranker.py` → `services/agent_api/tests/` | Test reranker **của recsys** → `services/recsys/tests/` |
| `docs/architecture.md`, `docs/adr/` | Bỏ — docs đã theo cấu trúc v2 |
| Thiếu | `feedback_processor.py`, `prediction_consumer.py` → `stream_consumer`; `eval/requirements-eval.txt` → `ml/agent_eval/requirements.txt`; `src/data_pipeline/streaming/__init__.py` xoá |

**Script không sửa được — làm tay trong PR GĐ2:**
1. **Compose dời vào `deploy/compose/`** → mọi đường dẫn tương đối (`context: .`, `./src`, `./dbt_project`, `./monitoring`…) tính từ thư mục mới: đổi thành `../../`, hoặc chạy `docker compose --project-directory .` trong Makefile (đề xuất: sửa `../../` để `docker compose -f` chạy được trực tiếp).
2. **Dockerfile**: vẫn `COPY src /app/src` và đường dẫn trong container `/app/src/feature_store/...`; CMD đã đổi sang `recsys_api.main:app` nên cần `COPY services/recsys/src` + `ENV PYTHONPATH`. Viết lại 6 Dockerfile theo mẫu ở trên.
3. **Đường dẫn trong container của Airflow/Spark** (`/opt/workspace/src/data_pipeline/jobs/...` trong DAG, mount `./src:/opt/workspace/src` ở `infra.yml`) — đổi cùng nhau, script cố ý không đụng đường dẫn tuyệt đối.
4. **`PYTHONPATH`**: script đặt `pythonpath` của pytest gồm 9 thư mục `src/`; CI và Docker cần tương đương tới khi có uv workspace (GĐ4).
5. README các thư mục (sơ đồ cây cũ) — sửa tay hoặc để GĐ5 (tài liệu).

**Import chéo ranh giới (vi phạm nguyên tắc #2, #3) — vẫn chạy nhờ `PYTHONPATH` chung, cần quyết định trước GĐ3:**
| Nơi import | Import gì | Hướng xử lý đề xuất |
|---|---|---|
| `agent_api/rag.py` | `recsys_api.vector_store`, hằng danh mục trong `recsys_api.reranker` | Đưa `vector_store` (client FAISS/Qdrant) vào `ecom_common` hoặc package riêng; hằng danh mục → config |
| `recsys/` (ml): `evaluate.py`, `retrieve.py`, `batch_infer.py`, `export_onnx.py`, `train_ltr.py` | `recsys_api.loaders/model/reranker/inference` | Chuyển `model.py` (kiến trúc Two-Tower) + feature dùng chung sang `ml/recsys`, serving phụ thuộc ngược lại (nguyên tắc #3) |
| `recsys_api/main.py`, `reranker.py` | `SASRec` trong `recsys/models/sasrec.py` | Như trên — serving phụ thuộc `ml/recsys` (chỉ `models/`) |
| `spark_jobs/jobs/build_*_local.py` | `recsys.data.*` | Đây là job chuẩn bị dữ liệu train → dời sang `ml/recsys` |
| DAG `prompt_eval_gate.py` | `agent_eval`, `agent_api.prompt_registry` | Image Airflow cần cả hai package |

**Bug có sẵn phát hiện khi chạy thử** (sửa ở PR riêng): `jobs/ab_significance.py` import `proportions_ztest` từ `scipy.stats` (hàm này ở `statsmodels`) → job không chạy được; không DAG nào gọi.


#### Kết quả PR GĐ2 (13/12/2026)
Đã làm tay (5 mục ở trên):
- Compose: `context: ../..`, mount `../../…`; chạy bằng `docker compose --env-file .env -f deploy/compose/<file>.yml` (Makefile đã thêm `--env-file .env`). Không dùng `--project-directory .` vì làm hỏng `../../`.
- Dockerfile service: `COPY services/<x>/src /app/src` + `ENV PYTHONPATH=/app/src`; `requirements.txt` ở gốc service; recsys/agent copy thêm `ml/recsys/src` (import chéo), recsys/consumer copy `ml/feature_store/feature_repo` vào `/app/ml/feature_store/feature_repo` (code mở Feast bằng đường dẫn tương đối). Consumer chạy `python -m stream_consumer.stream`. Mẫu `pyproject.toml` từng service để GĐ4.
- Spark/Airflow: image Spark `COPY pipelines/spark_jobs/src` + `PYTHONPATH=/opt/workspace/src`; DAG gọi `/opt/workspace/src/spark_jobs/jobs/*.py`; DAG retrain gọi `python -m recsys.*` (sửa luôn tên `build_faiss.py` không tồn tại → `build_faiss_index`).
- Đường dẫn theo `__file__`: `policy_engine` (→ `configs/policies`), `streamlit_app`, `export_onnx`, `ragas_eval`. Schema Avro nằm trong `ecom_common` (khai báo `package-data`).
- pytest đọc `testpaths` trong `pyproject.toml`; CI flake8 quét `services/ ml/ pipelines/ tools/ packages/`.

Kiểm: 83 pass / 5 skip (khớp baseline); flake8 0 lỗi; `docker compose config` hợp lệ cả 5 file; mọi nguồn `COPY` của Dockerfile tồn tại (trừ `artifacts/*` lấy qua DVC); image `stream_producer` build và import được.
**Chưa kiểm:** build image recsys/agent/nlp/consumer/spark (cần `artifacts/` từ DVC), smoke `/ready` cả stack, so kích thước image với baseline → làm khi chạy stack ở bước compose-and-gateway.

Bug có sẵn thêm: `stream_producer/avro_producer.py` lỗi `NameError: AvroSerializer` khi import nếu thiếu `fastavro` (annotation dùng tên chưa import) — hiện không ai import module này.
---

### Giai đoạn 3 — Tách file lớn
**Mục tiêu:** mỗi module một trách nhiệm, dễ test.
**Ước lượng:** 3–4 ngày · **Rủi ro:** trung bình (thuần cắt-dán nhưng dễ vỡ circular import)

Thứ tự (mỗi mục = 1 PR nhỏ):
- [ ] **`agent_api/main.py`** → `main.py` (tạo app), `lifespan.py` (khởi tạo graph, RAG, indexer, Kafka, checkpointer), `api/routes_chat.py`, `api/routes_kb.py`, `api/routes_admin.py`, `api/routes_health.py`, `api/schemas.py`, `deps.py`.
- [ ] **`recsys_api/main.py`** → tương tự: `routes_recommend.py`, `routes_session.py`, `routes_health.py`, `schemas.py`, `lifespan.py`.
- [ ] **`agent_api/graph.py`** →
  - `graph/state.py` (TypedDict state)
  - `graph/nodes/` (mỗi node 1 file: router, retrieve, call_tools, generate, summarize…)
  - `graph/routing.py` (conditional edges, `_is_kb_query`)
  - `graph/builder.py` (`build_graph`)
  - `graph/runner.py` (`run_graph_stream`)
- [ ] **`agent_api/rag.py`** → `rag/retriever.py`, `rag/pipeline.py`.
- [ ] **`recsys_api/reranker.py`** → `ranking/ltr.py`, `ranking/ensemble.py`, `ranking/features.py`.
- [ ] **recsys retrieval**: gộp 7 file thành `retrieval/faiss_index.py`, `retrieval/vector_store.py`, `retrieval/candidates.py` + 1 interface `Retriever` (Protocol) để chọn backend FAISS/Qdrant/ONNX bằng config.
- [ ] **`crawler/spiders/main.py`** → chuẩn Scrapy: `spiders/tiki_product.py`, `spiders/tiki_review.py`, `parsers/`, `items.py`, `pipelines.py`, `settings.py`.
- [ ] **`streamlit_app/app.py`** → `app.py` (entry), `pages/`, `components/`, `api_client.py`.
- [ ] **`eval_dataset.py`** → `ml/agent_eval/datasets/*.jsonl` + loader nhỏ.
- [ ] **`train_ltr.py`** → `features.py`, `dataset.py`, `train.py`, `evaluate.py`.

**Mẹo:** dùng `import-linter` để khóa luật phụ thuộc (ví dụ `services.*` không import `ml.recsys.training`), tránh tái phạm.

**Điều kiện hoàn thành:** không file `.py` nào > 500 dòng (trừ dữ liệu); test khớp; không có circular import.

---

### Giai đoạn 4 — Dependencies & CI
**Mục tiêu:** cài nhanh, reproducible, CI chạy theo phần bị sửa.
**Ước lượng:** 1–2 ngày · **Rủi ro:** trung bình

- [x] Chọn công cụ: **uv workspace** (uv 0.13.1) — xem mục 10.
- [x] Root `pyproject.toml`: project ảo (`package = false`), `[tool.uv.workspace]` liệt kê rõ 12 member (không dùng glob: `ml/feature_store`, `ml/nlp` không phải package; `pipelines/crawler` đã gỡ cùng Tiki), `environments = ["sys_platform == 'linux'"]`, nguồn torch CPU, cấu hình pytest/ruff/mypy chung.
- [x] Mỗi member có `pyproject.toml`, pin **chuyển nguyên** từ `requirements.txt` cũ (không đổi phiên bản trong PR này). Các service pin lệch nhau (fastapi 0.104/0.112/0.115, torch 2.1.1/2.1.2/2.3.1, feast 0.40/0.42, OpenTelemetry 1.21/1.27/1.28, python-json-logger 2.0/4.1…) → khai báo `conflicts` giữa các member: một `uv.lock`, uv giải riêng từng member. `package = …` trong `conflicts` uv ghi là thử nghiệm (có cảnh báo khi lock) — chấp nhận tới khi gom phiên bản (việc tiếp theo, rồi bỏ `conflicts`).
- [x] ~~Optional groups `gpu`/`eval`~~: extra theo phần cứng không chạy cùng `conflicts` giữa member ảo (uv báo "conflicting indexes for torch") → `Dockerfile.gpu` cài từ lock rồi thay `torch==2.1.1+cu121`. Nhóm test là `[dependency-groups] dev` trong từng member (nhóm dev của các member phải tương thích nhau vì không khai báo xung đột theo nhóm).
- [x] Xóa `requirements.txt`, `requirements-test.txt` ở gốc và 11 file con.
- [x] Dockerfile service: `uv sync --frozen --package <member> --no-dev --no-editable` vào `/opt/venv` (chỉ chép pyproject gốc, `uv.lock`, `packages/` và pyproject của member → lớp deps cache theo lock; `ecom_common` cài từ lock, bỏ mẹo `pip install --no-deps`). Image Spark giữ Python hệ thống của base (pyspark có sẵn) → stage `uv export` + `pip install` (thêm lại index torch CPU vì export không ghi). Code service vẫn chép `src/` + `PYTHONPATH` tới khi gỡ import chéo (GĐ3).
- [x] **CI mới** `ci_python.yml` (thay `ci_python_tests.yml`):
  - Job `changes`: `dorny/paths-filter` theo member, tính cả import chéo (agent ← recsys_api, recsys; spark ← recsys; agent_eval ← agent_api). Đổi pyproject gốc / `uv.lock` / `ecom_common` / script test → chạy tất cả.
  - Job `lint`: `uv lock --check` + `ruff check .`. ~~`ruff format --check`, `mypy`~~ → PR riêng (format cả repo là diff lớn thuần cơ học).
  - Job `test` (matrix theo member đổi): `scripts/test_package.sh <member>` (cài đúng deps member, venv riêng). Spark: Java 17 + Iceberg jar; Redis service cho agent; `check_schemas.py` chạy trong job `ecom-events`.
  - Job `dbt`: giữ `ci_dbt_tests.yml`.
- [ ] **`docker_build.yml`** matrix theo service — **hoãn**: chỉ chạy khi push `main` (deploy EC2, hiện chưa có EC2) nên không kiểm được; Dockerfile đổi bên trong, `-f`/compose path không đổi.
- [x] Bật `ruff` ở pre-commit thành chế độ chặn (ruff 0.17.7, cùng bản trong nhóm dev) với bộ quy tắc hiện đã sạch `E9, F63, F7, F82` (tương đương flake8 cũ). Bộ đích `E, F, I, B, UP, SIM` còn ~280 vi phạm → hook "chỉ báo"; sửa và bật chặn ở PR riêng.
- [ ] Đo lại thời gian CI so với baseline — đo sau khi PR chạy trên GitHub.

#### Kết quả PR GĐ4 (14/12/2026)
- Test từng member trong venv riêng = khớp môi trường chung cũ: ecom-common 39 (+6 skip), ecom-events 38, identity 9, agent-api 47 (+9 skip), recsys-api 7, stream-consumer 6, recsys-ml 11, agent-eval 12, spark-jobs 6 (Java 17 + Iceberg). Lộ ra 1 deps test thiếu bị môi trường chung che: `ecom_events` cần `opentelemetry-sdk`.
- `uv lock` 399 gói. Image build bằng uv (uv và file khai báo chỉ mount lúc cài, không nằm lại trong image): identity 349 MB (cũ 359), stream-producer 690 MB (cũ 700), recsys-api và agent-api build + import được (torch `2.1.1+cpu`); nlp, stream-consumer kiểm tới hết bước cài deps (bước sau cần `artifacts/` từ DVC); Spark: `uv export` 71 gói, `pip install --dry-run` trên Python 3.10 giải được. Base image `tabulario/spark-iceberg` chưa build lại.
- Venv của uv không có setuptools như Python hệ thống của `python:3.10-slim` → OpenTelemetry instrumentation 0.4x lỗi `pkg_resources`; mọi service pin `setuptools==79.0.1` (bản có sẵn trong image cũ).
- Lệnh: `make test PKG=<member>` / `scripts/test_package.sh all`; `make lint`.

**Điều kiện hoàn thành:** CI xanh; thay đổi 1 service chỉ chạy test/build service đó; thời gian CI giảm.

---

### Giai đoạn 5 — Hạ tầng, cấu hình, tài liệu
**Ước lượng:** 1–2 ngày · **Rủi ro:** trung bình (terraform state!)

- [ ] **Compose:** cân nhắc gộp bằng `include:` (Compose ≥ 2.20) hoặc `profiles:`; thêm `deploy/compose/README.md` giải thích file nào dùng khi nào. Cập nhật `Makefile`.
- [ ] **Terraform:** đổi thư mục `phase1` → `core`, `phase2` → `gpu_llm`.
  - ⚠️ Nếu dùng **local state** (`terraform.tfstate` trong thư mục): di chuyển cả state, chạy `terraform init` + `terraform plan` phải ra **"No changes"**.
  - Nếu dùng remote state (S3 backend): `key` không đổi thì không ảnh hưởng; vẫn phải `plan` để xác nhận.
  - `phase2` có đọc output của `phase1` qua `terraform_remote_state` không? → cập nhật path.
- [ ] **Config:**
  - Gom env vào `configs/env/` (`dev.env`, `staging.env`, `prod.env.example`); `.env.example` ở gốc chỉ trỏ tới đây.
  - Mỗi service có `settings.py` kế thừa `CommonSettings` — bỏ `os.getenv` rải rác.
  - `dbt profiles.yml`: chuyển sang dùng `env_var()` hết, không chứa secret.
- [ ] **Tài liệu:**
  - Viết lại phần "Project Structure" trong `README.md`.
  - Chuyển các README con về đúng vị trí mới, sửa link ảnh tương đối.
  - Thêm `docs/architecture.md` + `docs/adr/0001-monorepo-structure.md` ghi lý do tái cấu trúc.
  - `CONTRIBUTING.md`: cách thêm service mới, luật import.

---

## 6. Danh sách nơi tham chiếu đường dẫn cần sửa

Đây là phần dễ sót nhất. Trước khi merge GĐ 2, chạy:
```bash
grep -rnE "src/|src\.|docker-compose\.|dbt_project|airflow/dags|spark/|terraform/phase|loadtest_|scripts/|config/" \
  --include=*.py --include=*.yml --include=*.yaml --include=*.toml --include=*.sh \
  --include=Dockerfile* --include=*.md --include=Makefile --include=*.tf --include=*.tpl \
  --include=*.conf --include=*.json .
```

| Nơi | Cần sửa gì |
|---|---|
| `src/serving/*/Dockerfile`, `docker/Dockerfile.*`, `spark/Dockerfile.spark`, `streaming/*/Dockerfile` | `COPY` path, `CMD uvicorn <module>`, `entrypoint` |
| `docker-compose.app.yml` | `dockerfile:`, `volumes:` (`./artifacts/...`, `./model_cache/...`, `./kb-docs`, `./nginx/vllm.conf`) — **khi chuyển compose vào `deploy/compose/`, mọi `./` sẽ tính từ thư mục mới** → dùng `context: ../..` và `../../artifacts/...`, hoặc chạy `docker compose --project-directory .` |
| `docker-compose.batch_*.yml` | `dockerfile:`, volumes mount `dags/`, `src/`, `data/` |
| `docker-compose.infra.yml`, `.monitor.yml` | mount `monitoring/prometheus.yml`, `rules.yml`, grafana provisioning, alertmanager |
| `airflow/dags/*.py` | `command=` (`/opt/workspace/src/...`), `Mount(source=...)`, tên image |
| `.github/workflows/docker_build.yml` | `docker build -f ...`, lệnh SSM `docker compose -f docker-compose.app.yml ...` |
| `.github/workflows/ci_python_tests.yml` | `flake8 src/ airflow/dags/ tests/`, `pytest tests/` |
| `.github/workflows/ci_dbt_tests.yml` | `working-directory: dbt_project` |
| `terraform/phase2/user_data.sh.tpl`, `scripts/deploy_ec2.sh`, `scripts/ssm.sh` | path compose, path repo trên EC2 |
| `k8s/*/deployment.yaml` | command/args nếu có module path |
| `monitoring/prometheus.yml` | `rule_files:` path |
| `monitoring/grafana/provisioning/dashboards/dashboards.yaml` | path dashboards |
| `src/feature_store/feature_repo/feature_store.yaml` | `repo_path`, path offline store |
| `dbt_project/dbt_project.yml`, `.dbt/profiles.yml` | `profiles-dir` khi chạy trong Docker |
| `.dockerignore`, `.dvcignore`, `.gitignore`, `.sqlfluffignore` | pattern path |
| `.pre-commit-config.yaml`, `.hadolint.yaml` | `files:` / `exclude:` |
| `artifacts/**/*.dvc`, `.dvc/config` | DVC path tương đối (nếu di chuyển `artifacts/` — **khuyên giữ nguyên chỗ**) |
| `pyproject.toml` | `packages.find`, `pythonpath` |
| `README.md` và các README con | link ảnh, link file, lệnh mẫu |
| Code Python | `Path(__file__).parent...`, `os.path.join("src", ...)`, đường dẫn tới `prompts/`, `config/policies/input_rules.yaml`, `artifacts/` |

---

## 7. Chiến lược kiểm thử và xác minh

### Trước khi bắt đầu
- Baseline test (pass/skip/fail từng test).
- Golden output: lưu response JSON của các endpoint chính với input cố định (seed cố định, tắt cache).
- Kích thước image, thời gian build, thời gian CI.

### Sau mỗi PR
1. `make lint && make test` — số test pass ≥ baseline, không có test mới bị skip.
2. `docker compose build` cho service bị ảnh hưởng.
3. `docker compose up` + smoke test:
   ```bash
   curl -f localhost:8001/health
   curl -f -X POST localhost:8001/recommend -d @golden/recommend_req.json | diff - golden/recommend_resp.json
   curl -f localhost:8003/health
   curl -f localhost:8000/health   # nlp_api (kiểm tra port thật)
   ```
4. Kiểm tra log container 2 phút đầu: không có `ModuleNotFoundError`, `FileNotFoundError`, `PermissionError`.
5. Với GĐ có đụng Airflow: trigger DAG thủ công trên môi trường dev, chạy hết task.
6. Với GĐ có đụng terraform: `terraform plan` = No changes.

### Thêm test còn thiếu (làm song song, ưu tiên trước GĐ 3)
- [ ] Smoke test import: `python -c "import <pkg>.main"` cho mỗi service trong CI.
- [ ] Test API bằng `TestClient` (mock model/Redis) cho recsys_api và agent_api — để có lưới an toàn khi tách `main.py`.
- [ ] Test DAG: `python -c "from airflow.models import DagBag; assert not DagBag('pipelines/airflow/dags').import_errors"`.

---

## 8. Rủi ro và cách giảm thiểu

| # | Rủi ro | Mức | Giảm thiểu |
|---|---|---|---|
| 1 | Push nhầm `main` → auto deploy bản hỏng lên EC2 | Cao | Làm trên nhánh `slice-0/<việc>` tách từ `dev`; bật branch protection cho `main`; chỉ merge `dev` → `main` qua PR |
| 2 | Container lỗi lúc start dù test xanh (sai `CMD`, path volume, `envsubst` Feast) | Cao | Smoke test compose bắt buộc sau mỗi PR; thêm import smoke test vào CI |
| 3 | Volume mount compose sai sau khi chuyển file compose vào `deploy/compose/` | Cao | Dùng `--project-directory` ở Makefile hoặc sửa toàn bộ `../..`; kiểm tra `docker compose config` |
| 4 | Airflow DAG import lỗi / path trong container sai | Trung bình | Test DagBag; trigger thủ công |
| 5 | Terraform muốn tạo lại tài nguyên vì đổi thư mục/state | Cao | Backup state; `plan` phải No changes; có thể **hoãn** đổi tên terraform |
| 6 | DVC mất liên kết artifact | Trung bình | Giữ nguyên `artifacts/` ở gốc |
| 7 | Circular import khi tách `graph.py`, `main.py` | Trung bình | Tách `state`/`schemas` ra trước; dùng `import-linter` |
| 8 | Merge conflict nếu vẫn phát triển tính năng song song | Trung bình | Đóng băng tính năng trong GĐ 2 (big move), làm nhanh trong 1–2 ngày |
| 9 | Image GPU (`Dockerfile.gpu`) bị quên | Thấp | Đưa vào matrix build |
| 10 | Đổi tên image/ECR repo làm hỏng deploy | Trung bình | **Giữ nguyên tên image** (`recsys-api`, `agent-api`, `sentiment-api`, `recsys-consumer`, `recsys-producer`) |
| 11 | Viết lại lịch sử git để xóa file lớn làm hỏng clone khác | Trung bình | Chỉ `git rm` + gitignore; **không** rewrite history trừ khi chấp nhận force-push |

---

## 9. Kế hoạch rollback

- Mỗi giai đoạn là 1 PR → rollback = `git revert <merge-commit>`.
- Tag trước khi bắt đầu: `git tag pre-refactor-2026-12` và push tag.
- Image trên ECR được tag theo `sha` → có thể deploy lại image cũ:
  ```bash
  # trên EC2, sửa tag image trong .env.aws rồi
  docker compose --env-file .env.aws -f <compose> up -d
  ```
- Terraform: backup `terraform.tfstate` trước GĐ 5.

---

## 10. Các quyết định cần chốt trước khi làm

| # | Câu hỏi | Lựa chọn | Đề xuất |
|---|---|---|---|
| 1 | Công cụ quản lý deps | uv workspace / Poetry / giữ requirements.txt + pip-tools | **uv workspace** — nhanh, lock 1 file, hỗ trợ monorepo |
| 2 | Tên thư mục gốc | `services/pipelines/ml/deploy` (như trên) / giữ `src/` nhưng sắp xếp lại | Như trên — rõ vai trò online/offline/hạ tầng |
| 3 | Gộp compose | `include:` / `profiles:` / giữ 5 file | Giữ 5 file trong `deploy/compose/` + Makefile; cân nhắc `include` sau |
| 4 | Đổi tên terraform | Đổi ngay / hoãn | **Hoãn** nếu đang có hạ tầng chạy thật; làm sau cùng |
| 5 | GIF/ảnh lớn | Giữ / Git LFS / chuyển lên GitHub Release hoặc S3 + link | Chuyển GIF sang Release/S3, giữ PNG nhỏ |
| 6 | Xóa file lớn khỏi lịch sử git | Có (git filter-repo + force push) / Không | **Không**, trừ khi repo chỉ mình bạn dùng |
| 7 | Serving có import code `ml/recsys/models` không | Có (phụ thuộc package) / Chuyển hẳn sang ONNX | Ngắn hạn: phụ thuộc package; dài hạn: ONNX |
| 8 | Python version | Giữ 3.10 / lên 3.11–3.12 | Giữ 3.10 trong refactor, nâng cấp ở việc riêng |
| 9 | mypy | Bật strict ngay / dần dần | Dần dần, bắt đầu từ `ecom_common` |

---

## 11. Checklist tổng

| Giai đoạn | Nội dung | Ước lượng | Rủi ro | Trạng thái |
|---|---|---|---|---|
| 0 | Baseline, sửa 2 bug path, dọn file rỗng, gitignore, Makefile | 0.5–1 ngày | Thấp | ☑ |
| 1 | Package `ecom_common` (logging, tracing, redis, kafka, config) | 1–2 ngày | TB | ☑ (trừ kiểm Jaeger) |
| 2 | Di chuyển thư mục + sửa import + sửa mọi path | 2–3 ngày | Cao | ☑ |
| 3 | Tách file lớn (main, graph, rag, reranker, crawler, streamlit) | 3–4 ngày | TB | ☐ |
| 4 | uv workspace, pin deps, CI matrix + path filter, ruff | 1–2 ngày | TB | ☑ (trừ docker_build matrix, ruff format, mypy, mở rộng quy tắc ruff) |
| 5 | Compose, terraform, config tập trung, tài liệu | 1–2 ngày | TB | ☐ |
| **Tổng** | | **~9–14 ngày công** | | |

### Bug phát hiện trong quá trình làm (ghi vào đây, sửa ở PR riêng)
- [x] `agent_api/policy_engine.py` → mặc định `POLICY_RULES_PATH` tính `Path(__file__).parents[4]` lúc import; trong image (`/app/src/agent_api/…`) không đủ 4 cấp → `IndexError`, agent-api không khởi động được trong Docker từ GĐ2 (`e399889`). Image cũng không chép `configs/policies`. Phát hiện khi build image ở GĐ4; sửa ở PR riêng (`slice-0/fix-agent-policy-path`): tìm file ở thư mục cha khi tạo engine, image chép `configs/policies`.
- [x] `docker-compose.batch_prod.yml` → sai path `Dockerfile.airflow`
- [x] `airflow/dags/ecommerce_pipeline.py` → gọi `tiki_crawl.py` không tồn tại
- [x] `recsys_api/reranker.py` → `_get_ltr_model()` không gán `_ltr_model` (flake8 F824, CI đỏ)
- [x] `recsys_api/reranker.py` → booster LTR được load nhưng **không dùng** — blend là chủ ý (README mục IV), chỉ README phần tổng quan ghi lệch → đã sửa README. Gỡ lời gọi thừa và so LTR vs blend: `docs/design/recsys-v2.md` (lát 1).
- [ ] …
