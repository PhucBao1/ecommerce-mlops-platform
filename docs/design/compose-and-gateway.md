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
Người phát triển mở `http://shop.localhost` thay vì nhớ cổng. Không cần sửa `/etc/hosts` với Chrome/Edge, Firefox và curl ≥ 7.85: các công cụ này tự phân giải `*.localhost` về loopback theo RFC 6761. Đã thử 13/12/2026 trên Ubuntu (systemd-resolved, curl 8.16): `shop.localhost` → 127.0.0.1/::1. **Safari trên macOS không làm vậy** → getting-started ghi thêm dòng `/etc/hosts` cho người dùng Safari.

## 4. Kỹ thuật (lớp 2)

### 4.1 Cấu trúc file
```
deploy/compose/
  compose.yml              # include các file dưới, khai báo network nội bộ
  core.yml                 # traefik, postgres-app, redis, kafka, schema-registry, keycloak, identity, llm-gateway
  commerce.yml             # catalog, search, cart-order, payment-sim, review, notification, experiment, tracking-ingest
  ai.yml                   # recsys, agent, nlp, (enrichment, forecast, fraud sau)
  data.yml                 # spark, airflow, minio, iceberg catalog, metabase
  obs.yml                  # prometheus, grafana, jaeger, kafka-ui
  llm-local.yml            # ollama
  frontend.yml             # storefront, seller, ops
```
Mỗi service gắn `profiles:` trùng tên file (trừ `core` không có profile → luôn chạy). `Makefile`: `make up PROFILES="commerce frontend"` → `docker compose -f deploy/compose/compose.yml --project-directory . --profile commerce --profile frontend up -d`. `--project-directory .` giữ đường dẫn tương đối tính từ gốc repo (rủi ro #3 trong REFACTOR_PLAN).

Network: thay `my_shared_network` (external) bằng network do compose tạo (`ecom`). Bỏ bước tạo network tay.

### 4.2 Traefik
Cấu hình tĩnh `deploy/traefik/traefik.yml`: entrypoint `web` (:80), provider Docker với `exposedByDefault: false`, dashboard chỉ qua router có xác thực.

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
| `api.localhost/<service>` | service FastAPI | Prefix bị cắt trước khi tới service |
| `llm.localhost` | llm-gateway :4000 | Chỉ mạng nội bộ dùng; host này cho UI admin, có xác thực |
| `grafana.localhost`, `metabase.localhost`, `kafka.localhost`, `airflow.localhost`, `mlflow.localhost`, `traefik.localhost` | công cụ | Middleware `basicauth` (dev) → forward-auth Keycloak (sau) |

Hết xung đột cổng 3000: các container vẫn nghe 3000 bên trong, nhưng không publish ra host.

### 4.4 Gọi nội bộ
Service gọi nhau bằng DNS compose (`http://catalog:8000`), **không** qua Traefik — giữ JWT gốc và tránh thêm một bước. Frontend BFF (route handler Next.js chạy server) cũng gọi nội bộ.

### 4.5 Postgres app (ADR-0008)
Container `postgres-app` + script `deploy/compose/initdb/01-databases.sql` tạo các database và user riêng (danh sách ADR-0008). Mật khẩu lấy từ biến môi trường; script đọc qua `psql -v`.

## 5. ML/AI (lớp 3)
`nginx-vllm` bị thay bằng LiteLLM load balancing (xem [llm-gateway](llm-gateway.md)) → xóa khỏi `ai.yml` khi llm-gateway chạy.

## 6. Vận hành (lớp 4)
- Healthcheck compose cho mọi service dùng `/health`; `depends_on: condition: service_healthy` cho Postgres/Kafka/Keycloak.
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
- Trên EC2 dùng domain nào cho TLS (cần domain thật cho ACME)? Đề xuất: subdomain miễn phí hoặc chỉ HTTP + truy cập qua SSM port forwarding khi demo.

## 10. Nguồn
[Traefik — Docker provider (routing configuration)](https://doc.traefik.io/traefik/reference/routing-configuration/other-providers/docker/) 📘 · [Microsoft — Localhost TLD](https://learn.microsoft.com/aspnet/core/test/localhost-tld) 📘 · [curl #9192 — `*.localhost`](https://curl.se/bug/?i=9192) 📘 · Code: `docker-compose.app.yml`, `nginx/recsys.conf`, `nginx/vllm.conf`.
