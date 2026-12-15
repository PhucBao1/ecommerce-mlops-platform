# tracking-ingest

Nhận event hành vi từ giao diện (qua BFF `/api/track`), kiểm theo schema, gắn envelope và nhóm thí nghiệm, gửi Kafka `track.*.v1`. Lát 0 tối thiểu (US-0.9), lát 1 thêm Spark → `bronze.track_events`.
Thiết kế: [tracking-and-experiment mục 4.1](../../docs/design/tracking-and-experiment.md) · OpenAPI: [tracking-ingest.json](../../docs/reference/openapi/tracking-ingest.json) · Danh mục event: [TRACKING_PLAN](../../docs/product/TRACKING_PLAN.md).

## API
| Đường dẫn | Ghi chú |
|---|---|
| `POST /v1/track` | `{session_id, events: [{event, occurred_at, properties}]}`, 1–50 event → 202 `{accepted, rejected: [{index, code}]}` |
| `/health`, `/ready` (đọc được cấu hình thí nghiệm), `/metrics` | Không route qua Traefik — chỉ BFF gọi nội bộ |

- Không token → khách (`user_id = null`, `actor.id = "anonymous"`). Có token → phải hợp lệ, `aud tracking-ingest`, của user (agent → 403). `user_id` trong body → 422.
- Event sai bị bỏ riêng, cả lô không hỏng: `UNKNOWN_EVENT` (không có schema `track.*`), `UNKNOWN_PROPERTY` (thuộc tính ngoài schema — chặn PII lọt vào), `INVALID_PROPERTIES` (sai kiểu).
- `occurred_at` của client kẹp vào ±5 phút quanh giờ server; Kafka key = `session_id`.
- `experiment_assignments`: tính cục bộ bằng `ecom_common.experiments` từ `configs/experiments/*.yaml` theo `user_id`/`session_id`.
- Schema Registry/Kafka lỗi → 500, không gửi JSON thay thế (events-and-outbox).

Metric: `tracking_events_total{event, outcome=accepted|rejected}`.

## Chạy
```bash
make up PROFILES="commerce frontend obs"   # broker, schema-registry, tracking-ingest, storefront
docker exec recsys_broker kafka-console-consumer --bootstrap-server broker:29092 \
  --topic track.page.viewed.v1 --from-beginning --max-messages 1   # Avro nhị phân
```
Env: `OIDC_ISSUER`, `OIDC_AUDIENCE=tracking-ingest`, `KAFKA_BOOTSTRAP_SERVERS`, `SCHEMA_REGISTRY_URL`, `SCHEMA_AUTO_REGISTER` (dev `true`), `EXPERIMENTS_DIR`, `OTEL_EXPORTER_OTLP_ENDPOINT`.

## Test
```bash
make test PKG=tracking-ingest   # Kafka + Schema Registry giả (ecom_events.testing)
```
