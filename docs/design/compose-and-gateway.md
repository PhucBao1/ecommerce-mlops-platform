# Design doc: compose-and-gateway

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 0 · Service: Traefik, toàn bộ compose
Liên quan: [PRD lát 0](../product/prd/slice-0.md), [ADR-0003](../architecture/adr/0003-compose-first-k8s-later.md), [ADR-0006](../architecture/adr/0006-reverse-proxy-traefik.md), [ADR-0008](../architecture/adr/0008-postgres-single-instance-db-per-service.md), [repo-restructure](repo-restructure.md)

## 1. Bối cảnh và phạm vi
Hiện trạng (đọc `docker-compose.app.yml` và các file compose khác):
- 5 file compose, network ngoài dùng chung `my_shared_network`; phải tạo tay trước.
- Mỗi API tự publish cổng ra host: sentiment `8000`, recsys `8001`, producer `8002`, agent `8003`, ollama `11434`; Grafana và Metabase cùng `3000`.
- Đã dùng `profiles: [agent]` cho ollama, nginx-vllm, agent-api → profile không phải khái niệm mới với repo.
- `nginx-vllm` cân tải 2 replica vLLM bằng IP private gán cứng; comment ghi IP đổi mỗi khi Terraform tạo lại replica.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** một lệnh chạy được tổ hợp profile bất kỳ; chỉ Traefik publish cổng; định tuyến theo host; không xung đột cổng; dịch vụ quản trị có xác thực.
- **Không phải:** TLS trên EC2 (làm khi deploy lát 1); k8s (lát 5).

## 3. Sản phẩm (lớp 1)
Người phát triển mở `http://shop.localhost` thay vì nhớ cổng. `*.localhost` tự phân giải về loopback nên không cần sửa `/etc/hosts` — đã kiểm (13/12/2026): `getent hosts api.localhost` → `::1` trên Linux (systemd-resolved), `curl` và Chrome/Firefox tự xử lý theo RFC 6761.

## 4. Kỹ thuật (lớp 2)

### 4.1 Cấu trúc file
```
deploy/compose/
  compose.yml              # name: ecom; include các file dưới
  core.yml                 # traefik, postgres-app, redis, kafka, schema-registry (+ keycloak, identity, llm-gateway ở PR của chúng); network "ecom"
  commerce.yml             # tracking-ingest (lát 0); lát 1: catalog, search, cart-order, payment-sim, review, notification, experiment
  ai.yml                   # recsys, nlp, stream producer/consumer, qdrant; agent-api (profile agent)
  data.yml                 # spark, airflow, dbt, minio, iceberg catalog, mlflow, metabase, kafka connect
  obs.yml                  # prometheus, grafana, alertmanager, jaeger, exporter
  llm-local.yml            # ollama
  frontend.yml             # storefront, seller, ops (profile frontend, frontend-foundation)
  ports.dev.yml            # override: cổng hạ tầng trên 127.0.0.1 (HOST_PORTS=1)
  ports.aws.yml            # override EC2: giữ cổng Security Group đang mở (8000–8003, 6379, 4317)
  initdb/01-databases.sh   # ADR-0008
  batch.prod.yml           # Airflow CeleryExecutor — giữ riêng, không include (trùng tên service redis/postgres)
```
Mỗi service gắn `profiles:` trùng tên file (trừ `core` không có profile → luôn chạy). Profile phụ: `agent` (agent-api — EC2 Phase 1 không chạy agent, giữ như trước), `local-db` (Postgres riêng Airflow/MLflow khi không có RDS), `vllm`, `cluster` (Kafka 3 broker), `dev` (pgadmin). `Makefile`: `make up PROFILES="ai obs" [HOST_PORTS=1]` → `docker compose --env-file .env -f deploy/compose/compose.yml --profile ai --profile obs up -d`.

**Không** dùng `--project-directory .` như bản nháp: đã thử ở GĐ2, nó đổi gốc giải đường dẫn nên làm hỏng `../..`; compose giải đường dẫn tương đối theo thư mục file, nên mọi file dùng `../..` = gốc repo và chỉ cần `--env-file .env` (`.env` gốc không tự nạp).

Network: thay `my_shared_network` (external) bằng network do compose tạo, tên cố định `ecom` (DockerOperator của Airflow đọc `DOCKER_NETWORK=ecom`; `batch.prod.yml` gắn vào như external). Bỏ bước tạo network tay — tạo trước bằng `docker network create` còn làm compose báo lỗi nhãn.

`include` cần Compose ≥ 2.20 — đã kiểm: máy dev v5.1.1; EC2 cài `docker-compose-plugin` từ apt repo của Docker (`ec2.tf`, bản mới nhất), CI in phiên bản ở `ci_compose.yml`.

Giữ `container_name` cũ: dashboard Grafana và alert lọc theo tên container (`name=~"recsys.*"`). Hệ quả: không chạy được song song với container cũ cùng tên — xem mục 6 "Chuyển đổi".

### 4.2 Traefik
Cấu hình tĩnh `deploy/traefik/traefik.yml`: entrypoint `web` (:80), provider Docker với `exposedByDefault: false`, provider file `deploy/traefik/dynamic/` (middleware `admin-auth`, `strip-api-prefix`, `ratelimit-default`), dashboard chỉ qua router có xác thực. Image **traefik ≥ v3.6** — đã gặp khi chạy thử: v3.2 gọi Docker API 1.24, Docker Engine 29 từ chối (tối thiểu 1.40), router không nạp được. Basicauth đọc `usersFile` sinh bằng `make traefik-users` từ `.env` (không đặt mật khẩu trong label).

Theo [tài liệu Traefik](https://doc.traefik.io/traefik/reference/routing-configuration/other-providers/docker/) 📗: Traefik đọc label của container để tạo router/service; mặc định dùng cổng expose **đầu tiên** của container, nên mọi service ghi rõ `loadbalancer.server.port`; tài liệu khuyên **không** đặt dữ liệu nhạy cảm trong label.

Ví dụ label (recsys):
```yaml
labels:
  - traefik.enable=true
  - traefik.http.routers.recsys.rule=Host(`api.localhost`) && PathPrefix(`/recsys`)
  - traefik.http.routers.recsys.middlewares=strip-recsys,ratelimit-default
  - traefik.http.middlewares.strip-recsys.stripprefix.prefixes=/recsys
  - traefik.http.services.recsys.loadbalancer.server.port=8001
```

### 4.3 Bảng định tuyến
| Host / đường dẫn | Đích | Ghi chú |
|---|---|---|
| `shop.localhost` | storefront :3000 | |
| `seller.localhost` | seller :3000 | |
| `ops.localhost` | ops :3000 | |
| `auth.localhost` | keycloak :8080 | Issuer OIDC phải cố định theo host này (identity-and-auth) |
| `api.localhost/<service>` | service FastAPI | Prefix bị cắt trước khi tới service. Đã có: `identity`, `agent`, `recsys`, `nlp`, `stream-producer` |
| `mail.localhost` | mailpit :8025 | Hộp thư giả của môi trường dev, có xác thực |
| `llm.localhost` | llm-gateway :4000 | Chỉ mạng nội bộ dùng; host này cho UI admin, có xác thực |
| `grafana.localhost`, `metabase.localhost`, `kafka.localhost`, `airflow.localhost`, `mlflow.localhost`, `traefik.localhost` | công cụ | Middleware `basicauth` (dev) → forward-auth Keycloak (sau) |

Hết xung đột cổng 3000: các container vẫn nghe 3000 bên trong, nhưng không publish ra host.

### 4.4 Gọi nội bộ
Service gọi nhau bằng DNS compose (`http://catalog:8000`), **không** qua Traefik — giữ JWT gốc và tránh thêm một bước. Frontend BFF (route handler Next.js chạy server) cũng gọi nội bộ.

Trace (US-0.8): service Python gửi OTLP gRPC tới `jaeger:4317`, frontend gửi OTLP HTTP tới `jaeger:4318` (`OTEL_EXPORTER_OTLP_ENDPOINT` trong `frontend.yml`); `traceparent` đi theo lời gọi nội bộ nên BFF và service nằm chung một trace, phản hồi mang `X-Trace-ID`. Jaeger thuộc profile `obs` (UI `jaeger.<DOMAIN>` sau basicauth); không bật `obs` thì exporter chỉ log lỗi kết nối. Traefik chưa bật tracing — trace bắt đầu ở BFF/service.

### 4.5 Postgres app (ADR-0008)
Container `postgres-app` (image `pgvector/pgvector` cho `search_db`) + script `deploy/compose/initdb/01-databases.sh` tạo các database và user riêng (danh sách ADR-0008), thu quyền `CONNECT` của `PUBLIC` để user này không vào DB của service khác. Mật khẩu lấy từ biến `<SERVICE>_DB_PASSWORD`, truyền vào SQL qua `psql -v` (file `.sql` thuần không đọc được biến môi trường nên dùng `.sh`); để trống thì bỏ qua DB đó. Chỉ chạy khi volume trống. Đã kiểm: tạo `catalog_db`, `search_db` (+ `vector`), user `catalog` bị từ chối khi vào `search_db`.

## 5. ML/AI (lớp 3)
`nginx-vllm` bị thay bằng LiteLLM load balancing (xem [llm-gateway](llm-gateway.md)) → xóa khỏi `ai.yml` khi llm-gateway chạy.

## 6. Vận hành (lớp 4)
- Healthcheck compose cho mọi service dùng `/health`; `depends_on: condition: service_healthy` cho Postgres/Kafka/Keycloak. Đã có: traefik (`--ping`), postgres-app, keycloak (`/health/ready` cổng 9000), redis, broker, schema-registry.
- Kafka dùng named volume tại `/var/lib/kafka/data` (thư mục của image, chủ uid 1000). Bind `../../kafka-data` cũ do Docker tạo với chủ root → broker không ghi được trên máy mới clone (gặp khi chạy thử).
- **Chuyển đổi một lần** (máy dev đang chạy stack cũ, và EC2 trước khi merge `dev → main`): dừng project cũ (`docker compose -p <tên cũ> down` — tên cũ là thư mục chứa file compose, ví dụ `compose`/`repo`; hoặc `docker rm` các container trùng tên như `recsys_redis`, `minio_b`); thêm `POSTGRES_APP_ADMIN_PASSWORD`, `TRAEFIK_ADMIN_*` vào `.env.aws`; `make traefik-users ENV_FILE=.env.aws`. Volume đổi tiền tố project (`ecom_redis-data`…) nên Redis/Qdrant bắt đầu trống — Feast cần `materialize` lại, Qdrant cần index lại.
- Đo khi làm (13/12/2026, image có sẵn): `make up` (core) healthy sau 18 s.
- RAM ước tính cho từng tổ hợp profile ghi vào getting-started sau khi đo (`docker stats`).
- Kiểm tra trong CI: `docker compose config` cho từng tổ hợp profile chính.

## 7. Bảo mật và quyền riêng tư
- Chỉ Traefik publish cổng (80, và 443 khi lên EC2). Socket Docker mount **read-only** vào Traefik.
- Công cụ quản trị không bao giờ để công khai không xác thực.
- Rate limit mặc định (middleware `ratelimit`) cho `api.localhost` — xử lý C7 trong THREAT_MODEL_checkout.
- **Chú ý:** recsys hiện có `TRUST_PROXY_HEADERS`; sau Traefik phải bật và chỉ tin IP của Traefik, nếu không rate limit theo IP sai (đúng lỗi đã gặp với nginx: ghi đè `X-Forwarded-For`, ghi trong `nginx/recsys.conf`).

## 8. Phương án đã cân nhắc
- Giữ nhiều file `-f` + profile: được, nhưng `include` gom một điểm vào. Nếu bản Compose trên EC2 quá cũ, quay về `-f` (*`include` cần Compose ≥ 2.20 theo REFACTOR_PLAN — kiểm phiên bản trên EC2*).
- Định tuyến theo đường dẫn cho frontend (`localhost/shop`): loại vì Next.js cần `basePath`, cookie dễ lẫn giữa 3 app.

## 9. Câu hỏi mở
- Bỏ `container_name` (để compose đặt `ecom-<service>-1`) cho đỡ trùng với project khác trên cùng máy — cần sửa query cAdvisor trong dashboard/alert theo nhãn `com.docker.compose.service`.
- FastAPI sau `strip-api-prefix` không biết prefix → trang `/docs` qua `api.localhost/<service>/docs` gọi sai `openapi.json`; xử lý bằng `root_path` khi tách file main.py (GĐ3).
- Trên EC2 dùng domain nào cho TLS (cần domain thật cho ACME)? Đề xuất: subdomain miễn phí hoặc chỉ HTTP + truy cập qua SSM port forwarding khi demo.

## 10. Nguồn
[Traefik — Docker provider (routing configuration)](https://doc.traefik.io/traefik/reference/routing-configuration/other-providers/docker/) 📘 · Code: `docker-compose.app.yml`, `nginx/recsys.conf`, `nginx/vllm.conf`.
