# Mô hình đe dọa — Checkout (STRIDE)

> Trạng thái: Draft · Ngày: 12/12/2026 · Phạm vi: storefront → cart-order → payment-sim → Kafka
> Phương pháp: STRIDE theo từng luồng dữ liệu (DOCUMENTATION_PLAN mẫu số 8). Liên quan: ADR-0004, ADR-0009, `API_GUIDELINES.md`.

## Sơ đồ luồng
```mermaid
flowchart LR
  B[Trình duyệt] -->|HTTPS| T[Traefik]
  T --> BFF[Storefront BFF]
  BFF -->|JWT| CO[cart-order]
  CO -->|Idempotency-Key| P[payment-sim]
  P -.webhook.-> CO
  CO --> DB[(order_db)]
  CO --> OB[outbox] --> K[(Kafka)]
```

## Bảng đe dọa
| # | STRIDE | Đe dọa | Biện pháp | Trạng thái |
|---|---|---|---|---|
| C1 | Spoofing | Đặt đơn dưới danh nghĩa người khác (gửi `user_id` trong body) | Danh tính chỉ từ JWT (`API_GUIDELINES` mục 1.4) | Cần làm (lát 0) |
| C2 | Spoofing | Webhook thanh toán giả | Ký HMAC webhook, kiểm `payment_id` tồn tại và khớp số tiền | Cần làm |
| C3 | Tampering | Sửa giá ở client | Server tính lại giá từ catalog lúc checkout; bỏ qua giá client | Cần làm |
| C4 | Tampering | Số lượng âm / quá lớn | Validate Pydantic, giới hạn mỗi dòng | Cần làm |
| C5 | Repudiation | User chối đã đặt đơn | Log kiểm toán + event `order.order.placed.v1` có `actor`, `trace_id` | Cần làm |
| C6 | Info disclosure | Xem đơn người khác qua ID đoán được (IDOR) | Kiểm sở hữu ở mọi `GET /orders/{id}`; trả 404 | Cần làm |
| C7 | DoS | Spam checkout giữ hết hàng | Giữ hàng có TTL; rate limit theo user ở Traefik + service | Cần làm |
| C8 | DoS | Bấm thanh toán 2 lần → trừ 2 lần | `Idempotency-Key` bắt buộc | Cần làm |
| C9 | Elevation | Buyer gọi API seller đổi giá | Kiểm vai trò + `seller_id` từ token | Cần làm |
| C10 | Tampering | Event trùng gây trừ kho 2 lần | Consumer idempotent theo `event_id` | Cần làm |

## Kiểm thử bảo mật
Mỗi dòng C1–C10 có ít nhất một test tích hợp (TEST_STRATEGY mục "Security tests").
