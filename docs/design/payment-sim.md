# Design doc: payment-sim

Trạng thái: Implemented (lát 1: `simulated`, `cod`) · Ngày: 12/12/2026 · Lát cắt: 1 · Service: payment-sim
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [ADR-0004](../architecture/adr/0004-payment-simulated-first.md), [checkout-saga](checkout-saga.md), [THREAT_MODEL_checkout](../security/THREAT_MODEL_checkout.md) (C2, C8)

## 1. Bối cảnh và phạm vi
Thanh toán giả lập nhưng **cùng hình dạng với cổng Việt Nam** để lát 5 cắm VNPay sandbox không phải đổi saga. Luồng cổng VNPay theo các hướng dẫn tích hợp: tạo URL thanh toán có chữ ký HMAC-SHA512 → chuyển khách sang cổng → cổng trả khách về `ReturnUrl` **và** gọi IPN (server-to-server) báo kết quả ([hướng dẫn Laravel](https://viblo.asia/p/tich-hop-cong-thanh-toan-vnpay-voi-laravel-Az45bGD6KxY) 📙, [gói laravel-vnpay](https://packagist.org/packages/nguyenkhoi/laravel-vnpay) 📙). Các nguồn cùng nhấn mạnh:
- Cập nhật trạng thái đơn dựa trên **IPN**, không dựa trên Return URL (Return URL có thể bị khách sửa).
- Luôn kiểm chữ ký trước khi tin dữ liệu IPN.
- IPN có thể được gửi **nhiều lần** → xử lý idempotent ([vnpay.js best practices](https://vnpay.js.org/en/best-practices) 📙).
- Số tiền gửi cho VNPay nhân 100 — lỗi quên nhân rất hay gặp ([EzCode](https://viblo.asia/p/ezcode-bai-21-tich-hop-thanh-toan-vnpay-R5JRQ3DD4Gv) 📙).
**Tiền:** hệ thống dùng cent USD (ADR-0013). Provider nào cần đơn vị tiền khác (VNPay chỉ nhận VND) thì tự quy đổi trong `create` và lưu `provider_amount`, `provider_currency`, `fx_rate`; saga không biết chuyện quy đổi.
**Cập nhật (lát 5):** đã đọc tài liệu chính thức VNPay sandbox — các điểm trên được xác nhận, kèm mã phản hồi IPN và cơ chế gửi lại; xem [payment-sandbox](payment-sandbox.md). Endpoint IPN cần nhận cả GET (VNPay gọi bằng GET).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** interface `PaymentProvider` dùng được cho cổng thật; giả lập được mọi lỗi để test saga; không có dữ liệu thẻ.
- **Không phải:** đối soát ngân hàng. Sổ cái và trả tiền người bán: ([ledger-and-payout](ledger-and-payout.md)).

## 3. Sản phẩm (lớp 1)
Sau "Đặt hàng", khách sang trang thanh toán giả lập (`/pay/{payment_id}`, ghi rõ **"Môi trường thử nghiệm — không trừ tiền thật"**) với nút Thanh toán thành công / Thất bại / Hủy, rồi được đưa về trang kết quả đơn.

## 4. Kỹ thuật (lớp 2)

### 4.1 Interface
```python
class PaymentProvider(Protocol):
    name: str
    def create(self, session, payment) -> CreateResult        # provider_ref, redirect_url
    def verify_callback(self, params: dict) -> CallbackResult  # kiểm chữ ký, trả trạng thái
    def query(self, session, provider_ref) -> Outcome          # hỏi trạng thái cuối
    def close(self, session, provider_ref) -> Outcome          # đóng nếu chưa trả, trả trạng thái cuối
    def refund(self, session, payment, amount_cents) -> bool   # một phần hoặc toàn bộ; cổng tự chặn hoàn quá
```
Provider: `simulated` (lát 1), `cod` (lát 1, không có bước chuyển hướng), `vnpay_sandbox`, `momo_sandbox` (lát 5).

### 4.2 Dữ liệu (`payment_db`)
`payments(id, order_id UNIQUE, provider, amount_cents, currency='USD', provider_amount NULL, provider_currency NULL, fx_rate NULL, status{CREATED|SUCCEEDED|FAILED|CANCELLED|REFUNDED}, refunded_cents, provider_ref, created_at, version)`, `payment_callbacks(id, payment_id, provider, raw jsonb, signature_ok, outcome, received_at)` (lưu mọi callback làm bằng chứng), `simulated_gateway(provider_ref, status, amount_cents, refunded_cents)` (sổ riêng của "cổng": service chính chỉ biết kết quả qua IPN hoặc hỏi lại), `idempotency_keys`, `outbox`. Sổ cái và `refunds`: [ledger-and-payout](ledger-and-payout.md) 4.1.

### 4.3 API
| Endpoint | Ghi chú |
|---|---|
| `POST /v1/payments` | Service account cart-order; `Idempotency-Key`; `order_id` UNIQUE → gọi lại trả payment cũ |
| `GET /v1/payments/{id}`, `GET /v1/payments?order_ids=` | Trạng thái; dạng danh sách cho job đối soát |
| `POST /v1/payments/by-order/{order_id}:cancel` | Hỏi cổng trạng thái cuối, chưa trả thì đóng. Trả `SUCCEEDED` nếu khách đã kịp trả — cart-order **phải** đọc trạng thái này trước khi hủy đơn |
| `POST /v1/payments/{id}:refund` | Idempotency-Key; `amount_cents` (bỏ trống là hoàn phần còn lại), `return_id` (mỗi yêu cầu trả chỉ hoàn một lần), `seller_id`. Hoàn hết thì status mới thành `REFUNDED` |
| `POST /v1/providers/{name}/ipn` | Callback server-to-server; kiểm chữ ký → cập nhật **một lần** (chuyển trạng thái chỉ từ `CREATED`; báo thành công cho payment đã `CANCELLED` → tự hoàn tiền, `REFUNDED`) → outbox `payment.payment.succeeded.v1`/`failed.v1` |
| `GET /pay/{id}` (trang giả lập) | Chỉ có với provider `simulated` |

### 4.4 Provider `simulated`
- Ký callback bằng HMAC-SHA512 với secret riêng (giống cổng thật) → luồng kiểm chữ ký được test thật.
- Cấu hình chaos qua biến môi trường: `SIM_FAIL_RATE`, `SIM_LATENCY_MS`, `SIM_DUPLICATE_IPN_RATE` (gửi IPN 2–3 lần), `SIM_DROP_IPN_RATE` (không gửi IPN → saga phải dùng `query` khi hết hạn), `SIM_AUTO_PAY` (cho simulator/E2E, tự thanh toán không cần bấm).

## 5. ML/AI (lớp 3)
Không. Fraud (lát 4) có thể dùng tỉ lệ thanh toán thất bại theo user làm đặc trưng.

## 6. Vận hành (lớp 4)
- Metric: payment theo trạng thái, callback chữ ký sai, callback trùng bị bỏ qua.
- Cảnh báo khi callback chữ ký sai > 0 trong 5 phút (dấu hiệu bị giả mạo, C2).

## 7. Bảo mật và quyền riêng tư
- Không lưu, không nhận dữ liệu thẻ.
- Secret ký callback trong Secrets Manager (SECRETS_AND_ACCESS).
- Endpoint IPN không cần JWT (cổng gọi vào) nhưng bắt buộc chữ ký + kiểm số tiền khớp số đã gửi cho cổng (`provider_amount` nếu cổng dùng đơn vị tiền khác, ngược lại `amount_cents`).

## 8. Phương án đã cân nhắc
- Thanh toán đồng bộ trong một request (không chuyển hướng): đơn giản hơn nhưng không giống cổng thật → lát 5 phải sửa saga.

## 9. Câu hỏi mở
- MoMo có luồng khác (QR/app) — xem lại interface khi tới lát 5.

## 10. Nguồn
Các nguồn mục 1 (blog/gói cộng đồng, 📙) · [VNPay — Thanh toán PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) 📗 (chi tiết ở [payment-sandbox](payment-sandbox.md)) · [Shopify — hệ thống thanh toán chịu lỗi](https://shopify.engineering/building-resilient-payment-systems) 📗 · [Uber — sổ cái thanh toán](https://www.uber.com/blog/ubers-payments-platform) 📗. So sánh: [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 3.
