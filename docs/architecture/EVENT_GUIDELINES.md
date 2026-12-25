# Chuẩn event (Event Guidelines)

> Trạng thái: Draft · Ngày: 12/12/2026
> Nguồn: ARCHITECTURE_V2 mục 6, 11; [Transactional outbox](https://microservices.io/patterns/data/transactional-outbox.html); [Saga](https://microservices.io/patterns/data/saga.html). Thuật ngữ theo `GLOSSARY.md`.

## 1. Hạ tầng
- Kafka + Avro + Schema Registry (đã có trong `docker-compose.infra.yml`).
- Schema đặt trong `packages/ecom_events/src/ecom_events/schemas/<domain>/<entity>.<event>.v<n>.avsc` (chỉ record payload; envelope dùng chung ở `schemas/envelope.avsc`); package `ecom_events` cung cấp envelope, producer qua outbox, consumer idempotent.

## 2. Đặt tên
- Topic: `<domain>.<entity>.<event>.v<n>` — chữ thường, động từ quá khứ.
  - Ví dụ: `order.order.placed.v1`, `inventory.stock.reserved.v1`, `payment.payment.succeeded.v1`, `track.search.submitted.v1`, `agent.action.approved.v1`.
- Domain hợp lệ: `identity`, `catalog`, `search`, `order`, `inventory`, `payment`, `review`, `recsys`, `agent`, `experiment`, `fraud`, `track`, `promotion`.
- Key của message: ID thực thể chính (`order_id`, `product_id`, `session_id` cho `track.*`) để giữ thứ tự theo thực thể.

## 3. Envelope (bắt buộc)
| Trường | Kiểu | Bắt buộc | Ghi chú |
|---|---|---|---|
| `event_id` | string (UUID) | ✓ | Consumer dùng để khử trùng |
| `event_type` | string | ✓ | Trùng tên topic bỏ `.v<n>` |
| `schema_version` | int | ✓ | |
| `occurred_at` | timestamp-millis UTC | ✓ | Lúc xảy ra, không phải lúc gửi |
| `producer` | string | ✓ | Tên service |
| `trace_id` | string | ✓ | Nối với OpenTelemetry |
| `actor` | record `{type: user|agent|system, id, on_behalf_of}` | ✓ | Phân biệt người bấm và agent bấm hộ |
| `user_id` | string? | | Khi có |
| `session_id` | string? | | Bắt buộc với `track.*` |
| `anonymous_id` | string | | Cookie dài hạn của trình duyệt; đơn vị của thí nghiệm trên storefront |
| `simulated` | bool | ✓ | `true` khi do simulator sinh; `build_envelope` tự suy từ ID có tiền tố `sim-` |
| `experiment_assignments` | array `{experiment_id, variant}` | | Gắn bởi tracking-ingest hoặc service |
| `payload` | record theo từng event | ✓ | |

## 4. Tiến hóa schema
- Chế độ tương thích Schema Registry: **BACKWARD** (consumer mới đọc được event cũ).
- Được: thêm trường có giá trị mặc định. Không được: xóa trường, đổi kiểu, đổi nghĩa → tạo `v<n+1>` và chạy song song cho tới khi consumer chuyển xong.
- CI gác bằng `tools/check_schemas.py` (BACKWARD + không xoá trường — Avro BACKWARD tự nó vẫn cho xoá trường).

## 5. Phát event
- Service nghiệp vụ (catalog, cart-order, payment-sim, review): **chỉ qua outbox** — ghi bảng `outbox` trong cùng transaction với thay đổi nghiệp vụ; relay (polling publisher) đẩy lên Kafka và đánh dấu đã gửi.
- Bảng `outbox`: `id`, `topic`, `key`, `payload_avro`, `created_at`, `published_at`, `attempts`.
- Service AI và tracking-ingest: gửi thẳng (không có DB nguồn sự thật cần đồng bộ).

## 6. Tiêu thụ event
- **Idempotent bắt buộc** (outbox có thể gửi trùng): lưu `event_id` đã xử lý (bảng `processed_events` hoặc Redis set có TTL ≥ 7 ngày).
- Lỗi xử lý: retry có backoff; quá số lần → topic `<topic>.dlq` kèm lý do.
- Không giả định thứ tự giữa các thực thể khác nhau.

## 7. Danh mục event
| Topic | Producer | Consumer chính | Lát |
|---|---|---|---|
| `identity.user.registered.v1` | identity | notification | 0 |
| `identity.user.deleted.v1` | identity | mọi service giữ dữ liệu cá nhân (xóa/ẩn danh — DATA_PRIVACY) | 4 |
| `catalog.product.upserted.v1` | catalog | search (index), recommendation, agent RAG, enrichment (lát 3; thêm `seller_id`, `description`) | 1 |
| `search.query.served.v1` | search | Iceberg (đánh giá search, interleaving) | 1 |
| `order.order.placed.v1` / `.confirmed.v1` / `.cancelled.v1` / `.rejected.v1` | cart-order | notification, Iceberg, fraud, recommendation (đã mua, hàng thịnh hành) | 1 |
| `order.order.shipped.v1` / `.delivered.v1` | cart-order | notification, review (mở quyền đánh giá) | 1 |
| `inventory.stock.reserved.v1` / `.released.v1` / `.committed.v1` | cart-order | Iceberg, forecast, search (`in_stock`), recommendation (lọc hết hàng) | 1 |
| `payment.payment.succeeded.v1` / `.failed.v1` | payment-sim | cart-order (saga), Iceberg | 1 |
| `review.review.submitted.v1` | review | fraud (lát 4), catalog (điểm sao), recommendation (bỏ sản phẩm chấm 1–2 sao); nlp (sentiment) **tới hết lát 3** | 1 |
| `review.review.moderated.v1` | review | **nlp (sentiment), Feast từ lát 4** — chỉ review đã qua kiểm rủi ro; Iceberg, notification | 4 |
| `recsys.recommendation.served.v1` | recommendation | Iceberg, experiment | 1 |
| `experiment.exposure.logged.v1` | search, recommendation | Iceberg | 1 |
| `track.*.v1` (xem `TRACKING_PLAN.md`) | tracking-ingest | Iceberg; recommendation (`product.viewed`, `cart_item.added`) | 1 |
| `agent.action.proposed.v1` / `.approved.v1` / `.rejected.v1` / `.executed.v1` | agent | Iceberg, notification (`proposed` mang cờ `user_connected`) | 2 |
| `agent.feedback.given.v1` | agent | Iceberg, recsys | 2 |

| `inventory.stock.adjusted.v1` | cart-order | search (`in_stock`), forecast, Iceberg | 1 |
| `order.order.completed.v1` | cart-order | payment-sim (nhả tiền cho người bán), Iceberg | 3 |
| `order.return.requested.v1` / `.approved.v1` / `.rejected.v1` / `.refunded.v1` | cart-order | notification, Iceberg, recommendation (đã trả), fraud (lát 4) | 3 |
| `payment.refund.succeeded.v1` | payment-sim | cart-order (đóng yêu cầu trả), Iceberg | 3 |
| `payment.payout.succeeded.v1` / `.failed.v1` | payment-sim | notification, Iceberg | 3 |
| `promotion.coupon.granted.v1` (lượt dùng mã nằm trong `order.order.*`: `coupon_id`, `discount_cents` từng dòng) | cart-order | Iceberg (dữ liệu uplift), experiment | 3 |
| `fraud.risk.flagged.v1` | fraud | review (hàng đợi kiểm duyệt), ops | 4 |

**Chuyển đổi topic cũ:** `new_reviews` → `review.review.submitted.v1`; `recsys_predictions` → `recsys.recommendation.served.v1`; `agent_feedback` → `agent.feedback.given.v1`. Code của topic cũ đã gỡ ở cuối lát 2.
