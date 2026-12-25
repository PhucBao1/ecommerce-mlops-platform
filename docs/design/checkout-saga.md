# Design doc: checkout-saga

Trạng thái: Implemented (lát 1; mục 4.5 ở lát 2) · Ngày: 12/12/2026 · Lát cắt: 1 · Service: cart-order
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [ADR-0009](../architecture/adr/0009-checkout-saga-orchestration-outbox.md), [payment-sim](payment-sim.md), [events-and-outbox](events-and-outbox.md), [identity-and-auth](identity-and-auth.md), [THREAT_MODEL_checkout](../security/THREAT_MODEL_checkout.md), [TEST_STRATEGY mục 2](../quality/TEST_STRATEGY.md)

## 1. Bối cảnh và phạm vi
Service `cart-order` giữ giỏ hàng, tồn kho, đơn hàng, và điều phối saga checkout (ADR-0009). Thanh toán ở `payment-sim`. Phạm vi: giỏ, checkout, hủy đơn, vòng đời đơn tới `DELIVERED` (giao hàng giả lập). Lát 3 thêm mốc `COMPLETED` ([ledger-and-payout](ledger-and-payout.md) 4.3) và trả hàng ([returns](returns.md)).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** không bán quá tồn kho; không trừ tiền hai lần; mọi nhánh lỗi có bước bù; agent (lát 2) dùng cùng API.
- **Không phải:** phí vận chuyển thật, nhiều người bán trong một đơn tách kiện (lát 1: một đơn có thể nhiều người bán, không tách).

## 3. Sản phẩm (lớp 1)
Luồng: giỏ → checkout một trang (địa chỉ, phương thức thanh toán, xem lại) → trang thanh toán → xác nhận → lịch sử đơn. Metric: tỉ lệ checkout bắt đầu → thành công; tỉ lệ đơn bị từ chối do hết hàng; thời gian checkout.

## 4. Kỹ thuật (lớp 2)

### 4.1 Dữ liệu (`order_db`)
`carts(id, user_id | anonymous_id)`, `cart_items(cart_id, variant_id, quantity 1–10)`, `stock(variant_id, on_hand, reserved, version)` có CHECK `0 ≤ reserved ≤ on_hand`, `reservations(order_id, variant_id, quantity, status HELD|COMMITTED|RELEASED)`, `orders(id, user_id, checkout_key, status, total_cents, items_snapshot, shipping, payment_method, payment_id, payment_url, refund_status, cancel_reason, actor, expires_at, version)`, `order_status_history`, `idempotency_keys(scope, key, request_hash, status_code, response)`, `outbox`, `processed_events`. Hạn giữ hàng nằm ở `orders.expires_at`, không lặp lại ở từng dòng giữ.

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
  DELIVERED --> COMPLETED: khách bấm đã nhận / quá 4 ngày
  CONFIRMED --> CANCELLED: user hủy trước khi giao (hoàn tiền)
```
**Thêm trạng thái `AWAITING_PAYMENT`** so với GLOSSARY (thanh toán có bước chuyển hướng như cổng thật, xem payment-sim) → cập nhật GLOSSARY.

### 4.3 Các bước saga (cart-order điều phối)
| Bước | Việc | Nếu lỗi → bù |
|---|---|---|
| 1 | Đọc giỏ, lấy giá hiện tại (`GET /v1/variants?ids=`). Tổng khác `expected_total_cents` → 409 `PRICE_CHANGED`, chưa tạo gì | — |
| 2 | **Một transaction:** chiếm `Idempotency-Key`, tạo đơn `PENDING` + `items_snapshot`, giữ hàng từng dòng theo thứ tự `variant_id` bằng `UPDATE stock SET reserved = reserved + q WHERE on_hand - reserved >= q`, xóa hàng khỏi giỏ | Thiếu bất kỳ dòng nào → rollback về savepoint, đơn `REJECTED`, lưu phản hồi 409 `OUT_OF_STOCK`, giỏ giữ nguyên |
| 3 | Gọi payment-sim `POST /v1/payments` ngoài transaction (khóa suy ra từ `order_id`) → đơn `AWAITING_PAYMENT` | Lỗi gọi → 503, hàng vẫn giữ; gửi lại cùng khóa thì làm tiếp; không gửi lại thì job hết hạn nhả hàng |
| 4 | Nhận `payment.payment.succeeded.v1`, khớp số tiền → trừ `on_hand`, reservation `COMMITTED`, đơn `CONFIRMED` | Đơn đã `CANCELLED` → `refund_status=PENDING`, job hoàn tiền; không hồi sinh đơn |
| 4' | Nhận `payment.payment.failed.v1` hoặc job hết hạn → nhả reservation, đơn `CANCELLED` | — |
Mỗi bước ghi event vào outbox trong cùng transaction (`order.*`, `inventory.stock.*`).

### 4.4 API
| Endpoint | Ghi chú |
|---|---|
| `GET /v1/carts/me`, `POST /v1/carts/me/items`, `PATCH/DELETE /v1/carts/me/items/{variant_id}` | Giỏ hiển thị giá hiện tại từ catalog. Khách chưa đăng nhập: BFF gọi bằng service account `svc-storefront` + header `X-Anonymous-Id` |
| `POST /v1/carts/me:merge`, `POST /v1/carts/me:restore` | Gộp giỏ khách khi đăng nhập (US-1.6); đưa hàng của đơn hủy về giỏ cho "Thanh toán lại" (US-1.10) |
| `GET /v1/stock?variant_ids=` | Công khai; số còn lại chặn trên ở 10 để không lộ tồn kho |
| `POST /v1/checkout` | **Bắt buộc `Idempotency-Key`**; body: `address`, `payment_method{simulated|cod}`, `expected_total_cents`, `mandate_id` (tùy chọn, giỏ do trợ lý chọn), `coupon_code` (tùy chọn, xem [promotion-uplift](promotion-uplift.md) 4.1); trả `order_id`, `status`, `payment_redirect_url` |
| `GET /v1/orders`, `GET /v1/orders/{id}` | Chỉ đơn của mình (C6) |
| `POST /v1/orders/{id}:cancel` | Idempotency-Key; trước `SHIPPED` |
| `POST /v1/orders/{id}:complete` | Idempotency-Key; khách bấm "Đã nhận được hàng", token agent bị từ chối ([ledger-and-payout](ledger-and-payout.md) 4.3) |
| `/v1/seller/*` | Tồn kho, đơn, doanh số của shop: [seller-center](seller-center.md) 4.1 |
| Nội bộ: `POST /v1/orders/{id}:ship`, `:deliver` | Vai trò ops/admin; ngoài ra job giả lập vận chuyển theo `AUTO_SHIP_SECONDS`, `AUTO_DELIVER_SECONDS` |
| Nội bộ (làm cùng review): `GET /v1/internal/orders/{id}/items?user_id=` | Service account `svc-review`: kiểm đơn thuộc user, đã `DELIVERED` hoặc `COMPLETED`, có sản phẩm (dùng cho review "đã mua") |

COD: bỏ bước 3, đơn `CONFIRMED` ngay sau giữ hàng, thanh toán ghi nhận khi `DELIVERED`.

### 4.5 Agent (lát 2)
- `actor` lấy từ token (`azp`); `actor.type=agent` thì kiểm ủy quyền qua identity (identity-and-auth 4.3).
- **Đã mở cho token agent:**

| Việc | Scope | Chế độ tối thiểu |
|---|---|---|
| Đọc giỏ | `cart:read` | 1 |
| Đọc đơn (không trả địa chỉ, link thanh toán) | `order:read` | 1 |
| Thêm, đổi số lượng, bỏ món | `cart:write` | 2 |
| Hủy đơn | `order:cancel` | 2 |
| Đặt đơn COD trong hạn mức: `POST /v1/checkout:by-mandate` | `checkout:request` | 4, luôn hỏi thẳng identity (không cache) |

- Vẫn chỉ nhận token của khách: `me:merge`, `me:restore`, và `POST /v1/checkout`.
- Chế độ 4 có endpoint riêng, vì agent không gửi địa chỉ hay cách trả tiền: hai thứ đó lấy từ mandate. Bước tạo đơn (khóa giỏ, giữ hàng, `CONFIRMED`) dùng chung code với checkout của khách. `orders.mandate_id` giữ mandate đóng; bảng `mandate_holds` theo dõi các lần xin phép chưa có đơn. Chế độ 3: user tự checkout, kèm `mandate_id` thì cart-order hỏi identity `:verify-cart` trước khi tạo đơn; giỏ hoặc giá khác lúc duyệt → 409 `MANDATE_CART_CHANGED`. Chi tiết: [delegation-and-mandates](delegation-and-mandates.md).

### 4.6 Job nền
- Hết hạn reservation (mỗi phút): đơn `PENDING` hoặc `AWAITING_PAYMENT` quá 15 phút → `by-order/{id}:cancel` ở payment-sim, trả về trạng thái cuối (tránh hủy đơn đã trả tiền nhưng event đến trễ) → `CONFIRMED` nếu đã trả, `CANCELLED` nếu chưa. payment-sim không trả lời thì chưa hủy.
- Hoàn tiền đơn đã hủy và ghi nhận tiền COD (15 giây): thử lại tới khi xong.
- Trả hạn mức của lần đặt dở dang (30 giây): `mandate_holds` `PENDING` quá 2 phút.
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
- Giới hạn 3 đơn chưa trả tiền mỗi người (C7) là số chọn tay, chưa có dữ liệu để chỉnh.

## 10. Nguồn
[microservices.io — Saga](https://microservices.io/patterns/data/saga.html) 📗 · [Stripe — Idempotent requests](https://docs.stripe.com/api/idempotent_requests) 📗 · Bài gốc: [Sagas, 1987](https://www.cs.princeton.edu/research/techreps/598) 📙.

Cách làm của công ty: [Shopify — giữ hàng](https://shopify.engineering/scaling-inventory-reservations) 📗 · [Airbnb — chống trả tiền hai lần](https://medium.com/airbnb-engineering/avoiding-double-payments-in-a-distributed-payments-system-2981f6b070bb) 📗 · [Shopee — hủy đơn](https://shopee.vn/blog/cach-huy-don-tren-shopee/) 📗. So sánh từng bước và phần còn thiếu (đổi trả, trả tiền người bán, sổ cái): [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 1–8. Thời gian giữ hàng 15 phút và tập trạng thái là lựa chọn của dự án.
