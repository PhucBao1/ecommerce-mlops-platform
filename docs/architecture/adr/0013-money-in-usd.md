# ADR-0013: Giá và tiền trong hệ thống dùng USD; chỉ quy đổi VND ở cổng VNPay

Trạng thái: **Accepted** · Ngày chấp nhận: 13/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án
Liên quan: [ADR-0012](0012-data-sources-amazon-rees46-vispam.md) (giá gốc của Amazon là USD); [ADR-0004](0004-payment-simulated-first.md); design doc [catalog](../../design/catalog.md), [payment-sim](../../design/payment-sim.md), [payment-sandbox](../../design/payment-sandbox.md); [API_GUIDELINES](../API_GUIDELINES.md)

## Bối cảnh
- Catalog lấy từ Amazon Reviews 2023, giá gốc là USD lúc thu thập (ADR-0012).
- Thiết kế trước đó định quy đổi sang VND bằng tỉ giá cố định `USD_VND_RATE`, nên mọi trường tiền đều là `*_vnd`.
- Chủ dự án quyết định giữ USD, không quy đổi trong catalog.
- VNPay sandbox (lát 5) chỉ nhận tiền VND: tham số `vnp_CurrCode=VND`, `vnp_Amount` là số tiền × 100 ([VNPay sandbox — Thanh toán PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) 📗).

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Quy đổi sang VND khi nạp catalog (thiết kế cũ) | Giống sàn Việt; một đơn vị tiền từ đầu đến cuối | Giá là số đã bịa qua một tỉ giá; mất liên hệ với giá gốc khi so sánh nghiên cứu |
| **Giữ USD trong hệ thống, chỉ quy đổi ở biên VNPay** | Giá đúng dữ liệu gốc; không phải chọn tỉ giá cho cả catalog; vẫn demo được cổng Việt Nam | Giao diện tiếng Việt nhưng giá USD; có một điểm quy đổi phải làm cẩn thận |
| Giữ USD và đổi sang cổng nhận USD | Không phải quy đổi | Không demo được cổng Việt Nam; chưa kiểm tạo tài khoản sandbox từ Việt Nam |

## Quyết định
1. **Mọi số tiền trong hệ thống là số nguyên cent USD**, tên trường hậu tố `_cents` (`price_cents`, `amount_cents`, `max_order_cents`). Không dùng số thực. Phản hồi API có tiền kèm `"currency": "USD"` để sau này thêm đơn vị khác không phải đổi kiểu.
2. **Hiển thị:** `$159.00` qua `Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'})`; giao diện vẫn tiếng Việt.
3. **Chỉ provider `vnpay_sandbox` quy đổi:** lúc `create`, tính `amount_vnd = round(amount_cents × VNPAY_USD_VND_RATE / 100)` (số nguyên đồng). Lưu `amount_vnd` và `fx_rate` vào chính bản ghi payment. IPN và hoàn tiền so với số đã lưu, không tính lại. `VNPAY_USD_VND_RATE` là cấu hình cố định cho mô phỏng, không gọi API tỉ giá.
4. Trước khi chuyển sang VNPay, trang checkout hiện cả hai số: tổng USD và số VND sẽ bị trừ, kèm dòng "quy đổi theo tỉ giá cố định của môi trường thử nghiệm".

## Hệ quả
- Đổi tên mọi trường `*_vnd` sang `*_cents` trong design doc, PRD, tracking plan.
- Bỏ câu hỏi mở `USD_VND_RATE` ở data-foundation và PRD lát 1. Thay bằng `VNPAY_USD_VND_RATE`, chỉ cần khi làm lát 5.
- Ví dụ truy vấn có ràng buộc giá đổi sang đô ("dưới $50", "dưới 50 đô", "under 50"). Search phải hiểu các cách viết này (search 4.3).
- Rủi ro: lỗi ở điểm quy đổi (làm tròn, quên × 100 của VNPay). Giảm bằng test đơn vị cho hàm quy đổi và test IPN với số tiền lệch (PRD lát 5, US-5.5).
- Giao diện tiếng Việt với giá USD là điều khác thường. Ghi rõ đây là giới hạn của dữ liệu trong README và báo cáo.
