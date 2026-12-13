# Bắt đầu (Getting started)

> Trạng thái: Draft · Ngày: 12/12/2026 · Kiểu Diátaxis: tutorial
> ⚠️ Mô tả trạng thái **sau lát cắt 0**. Trước khi refactor xong, làm theo `README.md` gốc.

## Yêu cầu
- Docker + Docker Compose v2, RAM ≥ 16 GB (profile `core,commerce`), ≥ 24 GB nếu bật `ai,data`.
- Python 3.10 (giữ theo REFACTOR_PLAN quyết định #8) + `uv`; Node LTS + `pnpm`.

## 1. Cấu hình
```bash
cp .env.example .env          # đổi TRAEFIK_ADMIN_PASSWORD, POSTGRES_APP_ADMIN_PASSWORD, ADMIN_API_KEY
make traefik-users            # sinh deploy/traefik/users.htpasswd (basicauth cho công cụ quản trị)
```
Không cần `docker network create` hay sửa `/etc/hosts`: compose tự tạo network `ecom`, và `*.localhost` tự trỏ về 127.0.0.1 (đã kiểm trên Linux với systemd-resolved, Chrome/Firefox cũng tự xử lý).

## 2. Chạy nền tảng tối thiểu
```bash
make up                                # core: Traefik, Postgres app, Keycloak, LLM gateway, Redis, Kafka, Schema Registry
make up PROFILES="commerce"            # (sau lát 1) thêm service nghiệp vụ
uv run python tools/seed.py --sample   # (sau lát 1) 20 sản phẩm, 5 user mẫu
```
`make up` = `docker compose --env-file .env -f deploy/compose/compose.yml --profile ... up -d`. identity, llm-gateway sẽ vào `core` ở PR của chúng.

Chỉ Traefik publish cổng (80). Cần truy cập thẳng từ host (DVC → MinIO `localhost:9000`, Kafka `localhost:9092`, psql) thì thêm `HOST_PORTS=1` — mở cổng trên 127.0.0.1 theo `deploy/compose/ports.dev.yml`.

| Địa chỉ | Dịch vụ |
|---|---|
| `http://api.localhost/{recsys,nlp,agent,stream-producer}/...` | API (prefix bị cắt, rate limit theo IP) |
| `http://traefik.localhost`, `grafana`, `prometheus`, `jaeger`, `alertmanager`, `mlflow`, `metabase`, `qdrant`, `notebook` `.localhost` | Công cụ — basicauth `TRAEFIK_ADMIN_USER` |
| `http://airflow.localhost`, `minio.localhost`, `pgadmin.localhost` | Có đăng nhập riêng |
| `http://llm.localhost/ui` | LLM gateway (LiteLLM) — basicauth + đăng nhập bằng `LITELLM_MASTER_KEY` |
| `http://auth.localhost` | Keycloak — realm `ecom`; admin console `/admin` (tài khoản `KEYCLOAK_ADMIN_USER`). User mẫu: [deploy/idp/README.md](../../deploy/idp/README.md) |
| `http://s3.localhost` | S3 API của MinIO |

## 3. Chạy frontend
```bash
cd frontend && pnpm install && pnpm dev
```
Mở `http://shop.localhost`, `http://seller.localhost`, `http://ops.localhost`. Tài khoản mẫu trong `deploy/idp/README.md`.

## 4. Bật AI và dữ liệu (tùy chọn)
```bash
make up PROFILES="ai obs"                  # recsys, nlp, stream producer/consumer, Qdrant + Prometheus, Grafana, Jaeger
make up PROFILES="ai agent llm-local"      # thêm agent-api + Ollama
make up PROFILES="data local-db"           # Spark, MinIO, Airflow, MLflow, Metabase (+ Postgres riêng của Airflow/MLflow)
make ps                                    # trạng thái; make down để dừng mọi profile
```
Image recsys/nlp/agent/consumer cần `artifacts/` (DVC): `HOST_PORTS=1` rồi `dvc pull`.

## 5. Kiểm tra
```bash
uv run pytest -m "not e2e"
uv run python scripts/check_docs.py
```

## Tiếp theo
- Kiến trúc: `docs/architecture/ARCHITECTURE_V2.md`
- Quyết định: `docs/architecture/adr/README.md`
- Lộ trình: `docs/product/ROADMAP.md`
