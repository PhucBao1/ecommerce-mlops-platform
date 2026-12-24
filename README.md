# **E-commerce AI Platform — RecSys + LLM Shopping Agent, End-to-end MLOps**

- [**E-commerce AI Platform — RecSys + LLM Shopping Agent, End-to-end MLOps**](#e-commerce-ai-platform--recsys--llm-shopping-agent-end-to-end-mlops)
  - [I. Overview](#i-overview)
  - [II. Project Structure](#ii-project-structure)
  - [III. Data Pipeline — Crawl → Kafka → Spark/Iceberg → dbt](#iii-data-pipeline--crawl--kafka--sparkiceberg--dbt)
  - [IV. Feature Store \& ML Training](#iv-feature-store--ml-training)
  - [V. Deploy Serving Services (Docker Compose)](#v-deploy-serving-services-docker-compose)
  - [VI. Deploy the LLM Shopping Agent (LangGraph + RAG + vLLM)](#vi-deploy-the-llm-shopping-agent-langgraph--rag--vllm)
  - [VII. Deploy Infrastructure on AWS using Terraform](#vii-deploy-infrastructure-on-aws-using-terraform)
  - [VIII. CI/CD with GitHub Actions](#viii-cicd-with-github-actions)
  - [IX. Observability — Prometheus, Grafana, Jaeger](#ix-observability--prometheus-grafana-jaeger)
  - [X. Agent evaluation](#x-agent-evaluation)

## I. Overview

An end-to-end MLOps platform for e-commerce, built solo around a real dataset
crawled from Tiki: a product/review crawler feeds Kafka, Spark + Iceberg build a
lakehouse, dbt models the Gold layer, PhoBERT scores sentiment, a Two-Tower/SASRec
weighted ensemble ranks recommendations, FastAPI serves everything, and a hand-built
**LangGraph shopping agent (RAG + tool calling)**, served through **vLLM on a
real AWS GPU instance**, answers customer questions — all provisioned with
Terraform and shipped through GitHub Actions CI/CD.

Live demo recordings: recommendations + product search in [§V](#v-deploy-serving-services-docker-compose), the shopping agent chat in [§VI](#vi-deploy-the-llm-shopping-agent-langgraph--rag--vllm).

![Overall Architecture](docs/image/Recsys-overall.svg)

**Technology:**
* Source control: Git/GitHub
* CI/CD: GitHub Actions (OIDC → ECR → SSM rolling deploy, no static AWS keys)
* Build API: FastAPI
* Containerize application: Docker / Docker Compose
* Streaming: Apache Kafka (4 topics + dead-letter queue)
* Data lakehouse: Apache Spark 3.4, Apache Iceberg, dbt, Great Expectations
* Feature store: Feast (Redis online, Parquet/Iceberg offline)
* Vector retrieval: pgvector (search, agent policies), FAISS (offline)
* Cache: Redis (2-level cache + semantic cache for the agent)
* Orchestration: Apache Airflow
* Observability: Prometheus, Grafana, Jaeger (OpenTelemetry), DCGM Exporter (GPU)
* Infrastructure as Code: Terraform (VPC, EC2, GPU Spot, IAM/OIDC, Security Groups)
* Cloud platform: Amazon Web Services (EC2, S3, ECR, RDS, Secrets Manager)
* LLM serving: **vLLM** (GPU, OpenAI-compatible API, PagedAttention + continuous batching, AWQ quantization)

**Machine Learning Models:**
* Sentiment: [PhoBERT](https://huggingface.co/vinai/phobert-base) fine-tuned on real Vietnamese Tiki reviews, exported to ONNX
* Retrieval: Two-Tower (PyTorch, InfoNCE loss + in-batch negatives)
* Session-based: SASRec (self-attention transformer over purchase sequences)
* Reranking: explicit weighted multi-signal ensemble blend (an XGBoost LambdaMART LTR model was trained and evaluated, but is not used in serving — see §IV)
* RAG embedding: [Vietnamese Embedding Model](https://huggingface.co/dangvantuan/vietnamese-embedding) + cross-encoder reranker
* Agent LLM: Qwen2.5-7B-Instruct-AWQ served via vLLM on GPU

**Data Source:**
* Real Tiki e-commerce data, self-crawled with Scrapy: products, reviews, and categories across many product lines
* Fully processed into a Gold-layer star schema ready for both recommendation training and analytics

---

## II. Project Structure

```txt
├── services/                      # Mỗi service: src/<package>, tests/, Dockerfile, pyproject.toml (member uv)
│   ├── recommendation/            # FastAPI POST /v1/recommendations (NumPy, no PyTorch)
│   ├── catalog/ search/ cart_order/ payment_sim/ review/ notification/ identity/ experiment/ tracking_ingest/
│   ├── agent/                     # agent_api — LangGraph shopping agent, POST /v1/conversations/{id}/messages
│   └── nlp/                       # nlp_api — POST /predict (PhoBERT) and the review sentiment worker
├── packages/ecom_common/          # Shared lib: config, logging, tracing, Redis, Kafka, auth, Avro schemas
├── pipelines/
│   ├── spark_jobs/                # Spark ETL (bronze_to_silver, inference, Iceberg maintenance) + Dockerfile
│   ├── dbt/                       # Silver → Gold: dims/facts, SCD Type 2 snapshots
│   └── airflow/                   # DAGs: daily bronze→silver, batch inference, drift check
├── ml/
│   ├── recommendation/            # FastAPI POST /v1/recommendations (NumPy, no PyTorch)
│   ├── catalog/ search/ cart_order/ payment_sim/ review/ notification/ identity/ experiment/ tracking_ingest/
│   ├── nlp/                       # PhoBERT fine-tuning + ONNX export
│   ├── feature_store/             # Feast feature repo (Redis online, Parquet/Iceberg offline)
│   └── agent_eval/                # Task-based eval and quality gate for the agent
├── deploy/
│   ├── compose/                   # compose.yml + one file per profile
│   ├── terraform/                 # VPC, EC2 (GPU Spot/vLLM), S3, ECR, IAM/OIDC, RDS
│   ├── k8s/
├── configs/                       # env/, policies/ (agent input rules)
├── tools/                         # loadtest, scripts
├── monitoring/                    # Prometheus config + Grafana dashboards
├── kb-docs/                       # Policy documents backing agent RAG
└── docs/                          # Thiết kế, ADR, PRD, runbook
```

Compose file nằm trong `deploy/compose/`, nên luôn truyền `--env-file .env` (`.env` ở gốc repo không tự nạp) — hoặc dùng `make up-infra`, `make up-app`, ...

---

## III. Data Pipeline — Crawl → Kafka → Spark/Iceberg → dbt

**1. Ingestion.** Services with a business database publish events through a transactional
outbox; the storefront sends behaviour events through `tracking-ingest`. Topics and schemas:
[EVENT_GUIDELINES](docs/architecture/EVENT_GUIDELINES.md).

**2. Bronze → Silver (Spark + Iceberg).** `bronze_to_silver.py` runs text
cleaning, dedup, and a Great Expectations quality gate, then writes to Apache
Iceberg (ACID, time travel, schema evolution).

**3. Silver → Gold (dbt).** Star schema with `dim_product`, `dim_customer`,
`dim_brand`, `dim_seller`, `dim_date` around `fact_review` and
`fact_product_snapshot_daily`, plus `gold.experiment_results`, `gold_brand_health_daily`,
`gold_rfm_segments`, and SCD Type 2 snapshots.

![Gold layer data model](docs/image/Data_modeling.jpg)
*Real dbt-generated ER diagram of the Gold star schema.*

**4. Orchestration (Airflow).** The daily DAG chains the Spark job, ML batch
inference, the full dbt run (deps/staging/mart/snapshot/test) and a drift check.

```bash
make up PROFILES="data local-db"   # Airflow UI http://airflow.localhost
```

![Airflow DAG — real run](docs/image/Airflow.png)
*Real Airflow graph view of the daily bronze→silver DAG: Spark job, ML
inference, dbt chain, drift check, conditional retrain — from an actual run.*

<!-- ảnh Spark UI / Iceberg snapshot history: sẽ update sau -->

---

## IV. Feature Store & ML Training

Serving is done by `services/recommendation`, which loads NumPy arrays exported by
`ml/recsys/src/recsys/history/train.py` ([ADR-0017](docs/architecture/adr/0017-recommendation-service.md),
[recsys-v2](docs/design/recsys-v2.md)). The models below are earlier offline experiments on the
retired Tiki dataset; their serving code (`services/recsys`) was removed at the end of slice 2.

**Two-Tower retrieval** — user tower (id + numerical features) and item tower
(id + category + price + sentiment), trained with InfoNCE loss + in-batch
negatives, retrieved via FAISS.

**SASRec** — self-attention transformer over purchase sequences, for session-based,
cold-start friendly recommendations.

**Final ranking (removed with `services/recsys`) — explicit weighted ensemble**, replacing a single XGBoost LTR
model that had learned to lean almost entirely on `category_match`:

```
0.30 × Two-Tower semantic score + 0.20 × SASRec session score
  + 0.15 × trending/popularity   + 0.15 × Bayesian sentiment
  + 0.10 × category match        + 0.05 × category cross-sell
  + 0.05 × price closeness
```

Cross-sell weights are mined from real purchase history via market-basket / lift
analysis (`lift(A,B) = P(A,B) / (P(A)·P(B))`), replacing an earlier hardcoded
category-pair map.

```bash
export PYTHONPATH=ml/recsys/src:packages/ecom_common/src   # tới khi có uv workspace (GĐ4)
python -m recsys.train_model          # Two-Tower
python -m recsys.training.train_sasrec
python -m recsys.training.build_category_complements
```

MLflow tracks every run (metrics + model registry + artifacts); Optuna handles
hyperparameter search (`tune_optuna.py`).

![MLflow run — LTR LambdaMART, real params + metrics](docs/image/mlflow_1.png)
![MLflow run — model metrics charts](docs/image/mlflow_2.png)

---

## V. Deploy Serving Services (Docker Compose)

```bash
git clone https://github.com/PhucBao1/Ecommerce.git
cd Ecommerce
cp .env.example .env
make up PROFILES="ai"   # API: http://api.localhost/nlp/...
```

| Service | Port | Health check |
|---|---|---|
| `sentiment-api` (PhoBERT ONNX) | `8000` | `curl localhost:8000/health` |

The shop itself (storefront + commerce services + agent):

```bash
make up PROFILES="commerce frontend agent" ENV_FILE=data/dev/local.env
```

The recording below shows the first Streamlit demo, since replaced by the Next.js storefront.

![First demo — recommendations + product search](docs/image/recsys_demo.gif)

---

## VI. LLM Shopping Agent (LangGraph + LLM gateway)

A hand-rolled LangGraph `StateGraph` (model ↔ tools, at most 8 steps per turn) whose tools
are the shop's real APIs: search, catalog, reviews, recommendations, cart, orders, store policies.
Identity comes from the customer's JWT, exchanged at Keycloak for a narrow token per service.
Responses stream in the AI SDK UI message stream format. The model is reached only through the
**LLM gateway** (LiteLLM Proxy, alias `chat-default`), so switching models is a config change.

```bash
make up PROFILES="commerce frontend agent" ENV_FILE=data/dev/local.env
```

Details: [services/agent/README.md](services/agent/README.md), design: [docs/design/agent-v2.md](docs/design/agent-v2.md).

---

## VII. Deploy Infrastructure on AWS using Terraform

```bash
cd terraform
terraform init
terraform apply
```

Provisions VPC, a GPU Spot EC2 instance running vLLM, S3 (Iceberg lakehouse),
ECR repositories for every service image, an IAM/OIDC role for GitHub Actions,
RDS, and Secrets Manager — with an on-demand fallback toggle for when Spot GPU
capacity is unavailable.

![AWS S3 — real Iceberg lakehouse bucket](docs/image/AWS_S3_1.png)
*Real AWS Console: the lakehouse S3 bucket.*

![S3 warehouse/ — bronze/silver/gold/snapshots](docs/image/AWS_S3_2.png)
*Real Iceberg warehouse layout inside the bucket.*

![S3 gold/ — dbt mart tables written to S3](docs/image/AWS_S3_3.png)
*Real Gold-layer tables materialized by dbt, physically stored in S3.*

![AWS EC2 — instance running](docs/image/AWS_EC2.png)
![AWS ECR — pushed image repositories](docs/image/AWS_ECR.png)

---

## VIII. CI/CD with GitHub Actions

| Workflow | Trigger | Contents |
|---|---|---|
| `ci_python.yml` | Push/PR → main, dev | `uv lock --check` + ruff; pytest theo member uv bị ảnh hưởng (matrix, môi trường riêng từng member) |
| `ci_dbt_tests.yml` | PR → main | `dbt deps` + `dbt compile` (no live cluster needed) |
| `docker_build.yml` | Push → main | Build service images → Trivy security scan → push to ECR → rolling deploy to EC2 via SSM |

No SSH keys or static AWS credentials are stored in GitHub Secrets — the
workflow assumes an IAM role via **OIDC federation**, and the deploy step runs
remotely through **AWS SSM** Run Command.

![GitHub Actions — full green run: build, scan, push ECR, deploy EC2](docs/image/CI_CD.png)

---

## IX. Observability — Prometheus, Grafana, Jaeger

```bash
make up PROFILES="obs"     # http://prometheus.localhost, http://grafana.localhost
```

Alert rules: `monitoring/prometheus/rules.yml`. Dashboards: `monitoring/grafana/dashboards/`.

Every request carries a `trace_id`; Jaeger shows the distributed trace across
services.

![Grafana — RecSys SLO/overview: RPS, P95 latency, error rate](docs/image/Grafana_recsys_1.png)
![Grafana — RecSys stage breakdown + Redis cache hit rate](docs/image/Grafana_recsys_2.png)
![Grafana — Data pipeline: Kafka lag, DLQ, Redis ops, E2E freshness](docs/image/Grafana_datapipeline.png)
![Grafana — GPU/vLLM: utilization, VRAM, requests running/waiting, TTFT](docs/image/Grafana_vLLM_1.png)
![Grafana — GPU/vLLM: generation throughput, decode speed, prefix cache hit rate](docs/image/Grafana_vLLM_2.png)

---

## X. Agent evaluation

40 shopping tasks and 12 attack scenarios run against the real services with a simulated customer;
the score comes from the final cart/order state, not from the wording of the answer. Method, results
and limits: [docs/design/agent-eval.md](docs/design/agent-eval.md).

---

**Bao Nguyen** · pbao2910@gmail.com
