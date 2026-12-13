# Design doc: events-and-outbox

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 0 (thư viện), 1 (dùng cho checkout) · Service: `packages/ecom_events`, relay outbox, notification (lát 2)
Liên quan: [PRD lát 0](../product/prd/slice-0.md), [EVENT_GUIDELINES](../architecture/EVENT_GUIDELINES.md), [ADR-0009](../architecture/adr/0009-checkout-saga-orchestration-outbox.md), [TEST_STRATEGY](../quality/TEST_STRATEGY.md), [RUNBOOKS](../operations/RUNBOOKS.md) (RB-02, RB-03)

## 1. Bối cảnh và phạm vi
Đọc code hiện có (`streaming/producer/avro_producer.py`, `streaming/consumer/stream.py`, `schemas/*.avsc`):

| Điểm | Hiện trạng | Đánh giá |
|---|---|---|
| Producer | `acks=all`, `enable.idempotence=True`, snappy | Tốt — giữ |
| Schema Registry lỗi lúc khởi động | **Tự chuyển sang gửi JSON** trên cùng topic | Nguy hiểm: consumer Avro không đọc được; trộn hai định dạng trên một topic. Bỏ với event nghiệp vụ |
| Consumer | Tắt auto commit, commit offset chính xác sau khi xử lý xong batch | Tốt (at-least-once) — giữ |
| Khử trùng | Không có | Thiếu: event có thể bị xử lý lại khi consumer khởi động lại giữa batch |
| DLQ | `new_reviews_dlq`, JSON, có stage lỗi | Tốt — tổng quát hóa |
| `auto.offset.reset` | `latest` | Với consumer nghiệp vụ mới sẽ **mất** event phát ra trước khi group tồn tại → dùng `earliest` |
| Schema | `customer_id`, `ts` theo giây, không có envelope | Chuyển sang envelope (EVENT_GUIDELINES mục 3) |

Phạm vi doc này: thư viện `ecom_events` (envelope, producer, outbox, relay, consumer idempotent, DLQ) và lộ trình chuyển 3 topic cũ.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** một cách duy nhất để phát và tiêu thụ event; không mất event khi DB commit; không xử lý trùng; schema kiểm tương thích trong CI.
- **Không phải:** CDC (Debezium) — để sau nếu polling không đủ ([outbox pattern](https://microservices.io/patterns/data/transactional-outbox.html) nêu cả hai cách: polling publisher và transaction log tailing); exactly-once của Kafka transactions.

## 3. Sản phẩm (lớp 1)
Gián tiếp: thông báo đơn hàng, dashboard, gợi ý cập nhật theo event — đúng và không trùng. Metric vận hành: độ trễ outbox → Kafka (SLO 99% < 5 s), số event vào DLQ.

## 4. Kỹ thuật (lớp 2)

### 4.1 Gói `packages/ecom_events`
```
ecom_events/
  envelope.py        # Pydantic model Envelope + build_envelope(actor, trace_id từ OTel context)
  registry.py        # map event_type -> file .avsc; subject = "<topic>-value"
  schemas/<domain>/<event>.v<n>.avsc
  outbox.py          # add_event(session, topic, key, payload) — gọi trong transaction SQLAlchemy
  relay.py           # vòng lặp polling publisher
  producer.py        # gửi thẳng (service AI, tracking-ingest) — KHÔNG fallback JSON
  consumer.py        # @handler(topic) + khử trùng + DLQ + commit sau xử lý
  testing.py         # fixture Testcontainers Kafka/Postgres
```

### 4.2 Outbox (service có DB nghiệp vụ)
Bảng `outbox` (EVENT_GUIDELINES mục 5) + chỉ mục `(published_at) WHERE published_at IS NULL`.
```python
async with session.begin():
    order = Order(...); session.add(order)
    add_event(session, topic="order.order.placed.v1", key=order.id, payload={...})
# event chỉ tồn tại nếu transaction commit
```
**Relay** (một tiến trình mỗi service, chạy cùng image với lệnh khác):
1. `SELECT ... FROM outbox WHERE published_at IS NULL ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED`
2. Serialize Avro, gửi Kafka, chờ delivery report.
3. Đánh dấu `published_at`, tăng `attempts` nếu lỗi. Chu kỳ 200 ms khi có việc, 1 s khi rảnh.
4. Dọn dòng đã gửi sau 7 ngày.
`SKIP LOCKED` cho phép chạy 2 relay mà không gửi trùng cùng lúc (vẫn có thể trùng khi relay chết sau gửi trước đánh dấu → consumer phải idempotent).

Thứ tự: theo `id` trong một service; Kafka giữ thứ tự theo key (ID thực thể) trong một partition.

### 4.3 Consumer idempotent
```python
@handler("payment.payment.succeeded.v1", group="cart-order-saga")
async def on_payment_succeeded(evt: Envelope, session): ...
```
- Bảng `processed_events(consumer_group, event_id, processed_at)`, PK `(consumer_group, event_id)`.
- Với consumer có DB: insert `processed_events` **trong cùng transaction** với tác dụng nghiệp vụ → trùng thì vi phạm PK → bỏ qua. Không có DB (Feast, cache): Redis `SET NX` TTL 7 ngày.
- Commit offset sau khi transaction xong (giữ cách làm của `stream.py`).
- Lỗi: retry 3 lần (backoff 1/5/30 s) → `<topic>.dlq` với envelope gốc + `error`, `stage`, `attempts` (tổng quát hóa `send_to_dlq` hiện có).
- `auto.offset.reset=earliest` cho group mới.

### 4.4 Schema Registry
- Tương thích **BACKWARD** đặt theo subject khi đăng ký lần đầu.
- CI: script `tools/check_schemas.py` gọi endpoint kiểm tương thích của Schema Registry (container trong CI) cho mọi `.avsc` thay đổi → fail nếu phá tương thích. Endpoint: `POST /compatibility/subjects/{subject}/versions/latest` (body `{"schema": "<avsc dạng chuỗi>"}`, trả `is_compatible`); kiểm theo mức tương thích của subject, không đặt thì dùng mức global. Subject chưa tồn tại → bỏ qua (schema mới). Không cần thư viện riêng — gọi bằng `requests`.
- Không còn đăng ký tự động khi chạy production — schema đăng ký ở bước deploy.

### 4.5 Chuyển 3 topic cũ
| Topic cũ | Topic mới | Cách |
|---|---|---|
| `new_reviews` | `review.review.submitted.v1` | Lát 1: service `review` phát topic mới qua outbox; producer cũ phát song song cả hai tới hết lát 2; consumer sentiment đọc topic mới |
| `recsys_predictions` | `recsys.recommendation.served.v1` | recsys phát thẳng bằng `ecom_events.producer` |
| `agent_feedback` | `agent.feedback.given.v1` | Lát 2 cùng agent-v2 |
Trường `customer_id` → `user_id` trong envelope; `ts` (giây) → `occurred_at` (ms).

## 5. ML/AI (lớp 3)
Event là nguồn cho Iceberg Bronze: job Spark streaming đọc `*.v1` → bảng Bronze theo domain, giữ nguyên envelope (cột `experiment_assignments` dùng cho phân tích A/B). Thiết kế chi tiết ở `data-foundation`.

## 6. Vận hành (lớp 4)
- Metric: `outbox_pending`, `outbox_publish_latency_seconds`, `consumer_lag`, `dlq_messages_total`, `duplicate_events_skipped_total`.
- Cảnh báo theo SLO event (SLO.md) → RB-02, RB-03.
- Công cụ `tools/replay_dlq.py` (nêu trong RB-03) thuộc phạm vi doc này.

## 7. Bảo mật và quyền riêng tư
- Payload event nghiệp vụ không chứa email/SĐT/địa chỉ; dùng ID.
- `identity.user.deleted.v1` (lát 4): consumer của mọi service phải xử lý xóa/ẩn danh.
- C10 (event trùng trừ kho 2 lần) xử lý ở 4.3.

## 8. Phương án đã cân nhắc
- Gửi Kafka ngay sau commit DB (không outbox): loại — service chết giữa hai bước làm mất event ([outbox](https://microservices.io/patterns/data/transactional-outbox.html)).
- Debezium CDC: mạnh hơn nhưng thêm Kafka Connect; để khi cần.
- Giữ fallback JSON: loại (mục 1).

## 9. Câu hỏi mở
- Số partition mặc định cho topic mới (đề xuất 3 ở dev).
- Có giữ JSON cho `track.*` để tracking-ingest nhẹ hơn? Đề xuất: không, thống nhất Avro.

## 10. Nguồn
[microservices.io — Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html) 📗 · [microservices.io — Saga](https://microservices.io/patterns/data/saga.html) 📗 · [Confluent — Schema Registry API](https://docs.confluent.io/platform/current/schema-registry/develop/api.html) 📘 · Code: `streaming/producer/avro_producer.py`, `streaming/consumer/stream.py`, `streaming/feedback_processor.py`, `streaming/schemas/new_reviews.avsc`.
