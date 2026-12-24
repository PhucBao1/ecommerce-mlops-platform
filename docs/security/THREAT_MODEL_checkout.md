# Mô hình đe dọa — Checkout (STRIDE)

> Trạng thái: Implemented (lát 1) · Ngày: 12/12/2026 · Phạm vi: storefront → cart-order → payment-sim → Kafka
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
| C1 | Spoofing | Đặt đơn dưới danh nghĩa người khác (gửi `user_id` trong body) | Danh tính chỉ từ JWT (`API_GUIDELINES` mục 1.4) | Xong: `services/cart_order/tests/test_carts_orders.py` `test_c1_c3_identity_and_price_cannot_be_sent` |
| C2 | Spoofing | Webhook thanh toán giả | Ký HMAC webhook, kiểm `payment_id` tồn tại và khớp số tiền | Xong: `services/payment_sim/tests/test_payments.py` `test_c2_forged_callbacks_are_rejected` |
| C3 | Tampering | Sửa giá ở client | Server tính lại giá từ catalog lúc checkout; bỏ qua giá client | Xong: `services/cart_order/tests/test_checkout.py` `test_c3_us_1_7_ac3_price_change_is_shown_before_ordering` |
| C4 | Tampering | Số lượng âm / quá lớn | Validate Pydantic, giới hạn mỗi dòng | Xong: `services/cart_order/tests/test_carts_orders.py` `test_c4_quantity_limits` |
| C5 | Repudiation | User chối đã đặt đơn | Log kiểm toán + event `order.order.placed.v1` có `actor`, `trace_id` | Xong: `services/cart_order/tests/test_carts_orders.py` `test_c5_c9_actor_recorded_and_roles_checked` |
| C6 | Info disclosure | Xem đơn người khác qua ID đoán được (IDOR) | Kiểm sở hữu ở mọi `GET /orders/{id}`; trả 404 | Xong: `services/cart_order/tests/test_carts_orders.py` `test_c6_us_1_11_ac1_other_users_order_is_404` |
| C7 | DoS | Spam checkout giữ hết hàng | Giữ hàng có TTL; rate limit theo user ở Traefik + service | Xong: `services/cart_order/tests/test_checkout.py` `test_c7_limit_on_unpaid_orders`, `test_case_8_…` (nhả hàng khi hết hạn) |
| C8 | DoS | Bấm thanh toán 2 lần → trừ 2 lần | `Idempotency-Key` bắt buộc | Xong: `services/cart_order/tests/test_checkout.py` `test_case_4_double_click_in_parallel` |
| C9 | Elevation | Buyer gọi API seller đổi giá | Kiểm vai trò + `seller_id` từ token | Lát 1 chưa có API đổi giá; vai trò ops ở `:ship`/`:deliver` có test cùng C5. Phần seller: lát 3 |
| C10 | Tampering | Event trùng gây trừ kho 2 lần | Consumer idempotent theo `event_id` | Xong: `services/cart_order/tests/test_checkout.py` `test_case_5_7_c10_…` |

## Kiểm thử bảo mật
Mỗi dòng C1–C10 có ít nhất một test tích hợp (TEST_STRATEGY mục "Security tests").
