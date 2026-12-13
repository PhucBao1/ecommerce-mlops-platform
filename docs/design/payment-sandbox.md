# Design doc: payment-sandbox

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 5 · Service: payment-sim (provider `vnpay_sandbox`)
Liên quan: [PRD lát 5](../product/prd/slice-5.md), [ADR-0004](../architecture/adr/0004-payment-simulated-first.md), [ADR-0013](../architecture/adr/0013-money-in-usd.md), [payment-sim](payment-sim.md), [checkout-saga](checkout-saga.md), [THREAT_MODEL_checkout](../security/THREAT_MODEL_checkout.md) (C2, C8), [SECRETS_AND_ACCESS](../security/SECRETS_AND_ACCESS.md)

## 1. Bối cảnh và phạm vi
Interface `PaymentProvider` đã thiết kế theo hình dạng cổng Việt Nam (payment-sim). Lát 5 cắm **VNPay sandbox** để kiểm interface với cổng thật. MoMo để sau.
Tài liệu chính thức VNPay sandbox (đọc 12/2026, [Thanh toán PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) 📗):
- **Tạo URL thanh toán:** GET tới `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html` với `vnp_Version` 2.1.0, `vnp_Command=pay`, `vnp_TmnCode`, `vnp_Amount`, `vnp_CurrCode=VND`, `vnp_CreateDate` (yyyyMMddHHmmss, GMT+7), `vnp_IpAddr`, `vnp_Locale`, `vnp_OrderInfo`, `vnp_OrderType`, `vnp_ReturnUrl`, `vnp_ExpireDate`, `vnp_TxnRef`, `vnp_SecureHash`.
- `vnp_Amount` = số tiền × 100, không dấu phân cách; `vnp_TxnRef` phải duy nhất trong ngày.
- Chữ ký: HMAC-SHA512 trên các tham số sắp tăng dần theo tên, khóa `vnp_HashSecret`.
- **Return URL:** chỉ kiểm chữ ký và hiển thị, **không** cập nhật giao dịch.
- **IPN:** VNPay gọi server-to-server (GET, bắt buộc SSL). Kiểm chữ ký trước; tìm đơn theo `vnp_TxnRef`; kiểm số tiền khớp `vnp_Amount/100` và đơn còn chờ trước khi cập nhật. Thành công khi `vnp_ResponseCode` và `vnp_TransactionStatus` đều là `00`.
- **Trả lời IPN** bằng JSON `RspCode` + `Message`: `00` xác nhận thành công, `02` đơn đã xác nhận, `01` không tìm thấy đơn, `04` số tiền sai, `97` sai chữ ký, `99` lỗi khác. Với `01/04/97/99` hoặc timeout, VNPay gửi lại tối đa 10 lần, cách nhau 5 phút; với `00/02` thì dừng.
- Truy vấn kết quả và hoàn tiền: trang chỉ nêu endpoint `merchant_webapi/api/transaction`, chi tiết ở tài liệu API đầy đủ (*chưa đọc*).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** một đơn đi trọn qua VNPay sandbox; IPN idempotent đúng mã phản hồi; saga không đổi.
- **Không phải:** tài khoản merchant thật, đối soát ngân hàng.

## 3. Sản phẩm (lớp 1)
Checkout có lựa chọn "VNPay (sandbox)" khi bật cờ. Vì giá trong hệ thống là USD còn VNPay chỉ nhận VND, trước khi chuyển trang checkout hiện cả tổng USD lẫn số VND sẽ trừ, kèm dòng "quy đổi theo tỉ giá cố định của môi trường thử nghiệm" (ADR-0013); khách được chuyển sang trang VNPay sandbox, thanh toán bằng thẻ test, quay về trang kết quả (trạng thái lấy từ server, không từ tham số URL).

## 4. Kỹ thuật (lớp 2)
### 4.1 Provider `vnpay_sandbox`
| Hàm interface | Cài đặt |
|---|---|
| `create` | Quy đổi `amount_vnd = round(amount_cents × VNPAY_USD_VND_RATE / 100)` (số nguyên đồng), lưu `provider_amount=amount_vnd`, `provider_currency=VND`, `fx_rate` vào payment **trước** khi gửi; dựng tham số, `vnp_TxnRef = payment_id` (đảm bảo duy nhất), `vnp_Amount = amount_vnd*100`, `vnp_ExpireDate` = 15 phút (khớp TTL giữ hàng), ký HMAC-SHA512 → `redirect_url` |
| `verify_callback` | Bỏ `vnp_SecureHash`/`vnp_SecureHashType`, sắp tham số, ký lại, so sánh hằng thời gian |
| `query` | API truy vấn giao dịch (*đọc tài liệu đầy đủ khi làm*) — dùng cho job hết hạn của saga |
| `refund` | API hoàn tiền (*như trên*); số VND hoàn tính từ `fx_rate` đã lưu, không dùng tỉ giá hiện tại |

### 4.2 Xử lý IPN (đổi so với payment-sim)
```
verify chữ ký sai            → RspCode 97
không có payment             → 01
provider_amount*100 ≠ vnp_Amount → 04   (so với số đã lưu, không quy đổi lại)
payment đã SUCCEEDED/FAILED  → 02   (không xử lý lại)
cập nhật trạng thái + outbox → 00
lỗi bất ngờ                  → 99   (VNPay sẽ gửi lại)
```
Cập nhật và ghi outbox trong **một transaction**, điều kiện `status='CREATED'` → gọi lại không tạo event trùng. Lưu mọi callback thô (`payment_callbacks`).
Endpoint IPN payment-sim (POST) bổ sung GET cho VNPay; route công khai qua Traefik bằng HTTPS (yêu cầu SSL của VNPay) → cần domain + TLS (câu hỏi mở của compose-and-gateway).

### 4.3 Cấu hình
`VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET` trong Secrets Manager; `VNPAY_USD_VND_RATE` (tỉ giá cố định cho mô phỏng, không gọi API tỉ giá); `VNPAY_RETURN_URL`, `VNPAY_IPN_URL` theo môi trường. Đăng ký IPN URL với VNPay sandbox.

## 5. ML/AI (lớp 3)
Không.

## 6. Vận hành (lớp 4)
- Test đơn vị cho hàm quy đổi: làm tròn, số tiền rất nhỏ (1 cent), đơn lớn; IPN với `vnp_Amount` lệch 1 đồng phải trả `04`.
- Metric theo `RspCode` trả về; cảnh báo khi `97` > 0 (giả mạo) hoặc `04` > 0 (lệch số tiền).
- Runbook: IPN không tới (kiểm DNS/TLS/đăng ký URL) → job hết hạn dùng `query`.

## 7. Bảo mật và quyền riêng tư
C2 (callback giả): chữ ký + số tiền + trạng thái; C8 (trừ tiền hai lần): `vnp_TxnRef` duy nhất theo payment + Idempotency-Key ở saga. Không lưu thông tin thẻ (khách nhập trên trang VNPay).

## 8. Phương án đã cân nhắc
- Dùng thư viện cộng đồng cho VNPay: tiện nhưng phải tự kiểm; logic ký ngắn, tự viết theo tài liệu chính thức để hiểu và test được.

## 9. Câu hỏi mở
- Giá trị `VNPAY_USD_VND_RATE`: chọn một lần khi làm lát 5, ghi vào README.
- Domain công khai cho IPN khi chỉ bật cloud lúc demo: dùng tunnel tạm thời có HTTPS? *Chưa research.*

## 10. Nguồn
[VNPay sandbox — Thanh toán PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) 📗.
