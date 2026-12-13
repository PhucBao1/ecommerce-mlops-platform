# Design doc: checkout-saga

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 1 · Service: cart-order
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [ADR-0009](../architecture/adr/0009-checkout-saga-orchestration-outbox.md), [payment-sim](payment-sim.md), [events-and-outbox](events-and-outbox.md), [identity-and-auth](identity-and-auth.md), [THREAT_MODEL_checkout](../security/THREAT_MODEL_checkout.md), [TEST_STRATEGY mục 2](../quality/TEST_STRATEGY.md)

## 1. Bối cảnh và phạm vi
Service `cart-order` giữ giỏ hàng, tồn kho, đơn hàng, và điều phối saga checkout (ADR-0009). Thanh toán ở `payment-sim`. Phạm vi: giỏ, checkout, hủy đơn, vòng đời đơn tới `DELIVERED` (giao hàng giả lập). Đổi trả để sau.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** không bán quá tồn kho; không trừ tiền hai lần; mọi nhánh lỗi có bước bù; agent (lát 2) dùng cùng API.
- **Không phải:** phí vận chuyển thật, nhiều người bán trong một đơn tách kiện (lát 1: một đơn có thể nhiều người bán, không tách).

## 3. Sản phẩm (lớp 1)
Luồng: giỏ → checkout một trang (địa chỉ, phương thức thanh toán, xem lại) → trang thanh toán → xác nhận → lịch sử đơn. Metric: tỉ lệ checkout bắt đầu → thành công; tỉ lệ đơn bị từ chối do hết hàng; thời gian checkout.

## 4. Kỹ thuật (lớp 2)

### 4.1 Dữ liệu (`order_db`)
`carts(id, user_id, status, version)`, `cart_items(cart_id, variant_id, quantity)`, `stock(variant_id, on_hand, reserved, version)`, `reservations(id, order_id, variant_id, quantity, expires_at, status)`, `orders(id, user_id, status, total_cents, items_snapshot jsonb, payment_id, actor jsonb, delegation_id, created_at, version)`, `order_status_history`, `idempotency_keys(key, user_id, request_hash, response, created_at)`, `outbox`, `processed_events`.

### 4.2 Máy trạng thái đơn
```mermaid
stateDiagram-v2
  [*] --> PENDING: POST /v1/checkout
  PENDING --> REJECTED: hết hàng
  PENDING --> AWAITING_PAYMENT: giữ hàng xong
  AWAITING_PAYMENT --> CONFIRMED: payment.succeeded
  AWAITING_PAYMENT --> CANCELLED: payment.failed / hết hạn 15 phút / user hủy
  CONFIRMED --> SHIPPED
  SHIPPED --> DELIVERED
  CONFIRMED --> CANCELLED: user hủy trước khi giao (hoàn tiền)
```
**Thêm trạng thái `AWAITING_PAYMENT`** so với GLOSSARY (thanh toán có bước chuyển hướng như cổng thật, xem payment-sim) → cập nhật GLOSSARY.

### 4.3 Các bước saga (cart-order điều phối)
| Bước | Transaction cục bộ | Nếu lỗi → bù |
|---|---|---|
| 1 | Tính lại giá từ catalog (`GET /v1/variants/{id}/price`), tạo đơn `PENDING` + `items_snapshot` | — |
| 2 | Giữ hàng: `UPDATE stock SET reserved = reserved + q WHERE on_hand - reserved >= q` cho từng dòng, cùng transaction; tạo `reservations` hết hạn 15 phút | Thiếu bất kỳ dòng nào → rollback cả transaction, đơn `REJECTED`, event `order.order.rejected.v1` |
| 3 | Gọi payment-sim `POST /v1/payments` (Idempotency-Key = `order_id`) → nhận `redirect_url`; đơn `AWAITING_PAYMENT` | Lỗi gọi → retry; quá hạn → nhả hàng, `CANCELLED` |
| 4 | Nhận `payment.payment.succeeded.v1` → trừ `on_hand`, reservation `COMMITTED`, đơn `CONFIRMED` | — |
| 4' | Nhận `payment.payment.failed.v1` hoặc job hết hạn → nhả reservation, đơn `CANCELLED` | — |
Mỗi bước ghi event vào outbox trong cùng transaction (`order.*`, `inventory.stock.*`).

### 4.4 API
| Endpoint | Ghi chú |
|---|---|
| `GET /v1/carts/me`, `POST /v1/carts/me/items`, `PATCH/DELETE /v1/carts/me/items/{variant_id}` | Giỏ hiển thị giá hiện tại từ catalog |
| `POST /v1/checkout` | **Bắt buộc `Idempotency-Key`**; body: `address_id` hoặc địa chỉ, `payment_method{simulated|cod}`; trả `order_id`, `status`, `payment_redirect_url` |
| `GET /v1/orders`, `GET /v1/orders/{id}` | Chỉ đơn của mình (C6) |
| `POST /v1/orders/{id}:cancel` | Idempotency-Key; trước `SHIPPED` |
| Nội bộ: `POST /v1/orders/{id}:ship`, `:deliver` | Service account (giả lập vận chuyển) |
| Nội bộ: `GET /v1/internal/orders/{id}/items?user_id=` | Service account `svc-review`: kiểm đơn thuộc user, đã `DELIVERED`, có sản phẩm (dùng cho review "đã mua") |

COD: bỏ bước 3, đơn `CONFIRMED` ngay sau giữ hàng, thanh toán ghi nhận khi `DELIVERED`.

### 4.5 Agent (chuẩn bị cho lát 2)
- `actor` lấy từ token (`azp`); `actor.type=agent` thì kiểm ủy quyền qua identity (identity-and-auth 4.3).
- Chế độ 4: `POST /v1/checkout` kèm `mandate_id` (mandate mở) → gọi identity `POST /v1/mandates/{id}:authorize` với giỏ hiện tại, nhận mandate đóng, lưu vào `orders.mandate_id`, rồi `delegations/{id}:consume`. Chế độ 3: user tự checkout, cart-order kiểm giỏ khớp `cart_hash` của mandate đóng đã duyệt. Chi tiết: [delegation-and-mandates](delegation-and-mandates.md).

### 4.6 Job nền
- Hết hạn reservation (mỗi phút): đơn `AWAITING_PAYMENT` quá 15 phút → hỏi payment-sim trạng thái cuối (tránh hủy đơn đã trả tiền nhưng event đến trễ) → `CANCELLED` nếu chưa trả.
- Đối soát hằng ngày: đơn `CONFIRMED` phải có payment thành công và ngược lại; lệch → cảnh báo.

## 5. ML/AI (lớp 3)
Không trong lát 1. Fraud (lát 4) tiêu thụ `order.*`.

## 6. Vận hành (lớp 4)
- SLO checkout 99,5%, p95 < 1,5 s cho `POST /v1/checkout` (không tính thời gian người dùng ở trang thanh toán).
- Metric: đơn theo trạng thái, tỉ lệ `REJECTED`, reservation hết hạn, thời gian từng bước saga. Runbook RB-01.
- Load test k6: 50 người cùng mua một sản phẩm còn 10 cái → đúng 10 đơn thành công.

## 7. Bảo mật và quyền riêng tư
Xử lý C1, C3, C4, C6, C7, C8, C10 của THREAT_MODEL_checkout (giá tính ở server, số lượng giới hạn, idempotency, kiểm sở hữu, giữ hàng có hạn). Địa chỉ giao hàng là dữ liệu cá nhân: chỉ lưu trong `orders`, không đưa vào event.

## 8. Phương án đã cân nhắc
- Khóa bi quan (`SELECT … FOR UPDATE`) trên `stock`: được, nhưng câu `UPDATE … WHERE on_hand - reserved >= q` nguyên tử đủ và ít khóa hơn.
- Trừ kho thẳng không giữ hàng: loại — thanh toán thất bại phải cộng lại, dễ lệch.

## 9. Câu hỏi mở
- Guest checkout (Baymard khuyên nên có) — quyết định ở [storefront-ui](storefront-ui.md) mục 9.

## 10. Nguồn
[microservices.io — Saga](https://microservices.io/patterns/data/saga.html) 📗 · [Stripe — Idempotent requests](https://docs.stripe.com/api/idempotent_requests) 📗 · Thiết kế giữ hàng và trạng thái là đề xuất của tôi.
