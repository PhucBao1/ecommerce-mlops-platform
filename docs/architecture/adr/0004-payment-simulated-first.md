# ADR-0004: Thanh toán giả lập trước, sandbox VNPay/MoMo sau

Trạng thái: **Accepted** · Ngày chấp nhận: 12/12/2026 · Phiên bản: 1
Liên quan: ARCHITECTURE_V2 mục 7; ADR-0009

## Bối cảnh
- Checkout cần bước thanh toán để chạy saga đầy đủ; agent ở chế độ 4 cần thanh toán thật sự xảy ra.
- Sandbox cổng thật cần đăng ký tài khoản, phụ thuộc bên ngoài, khó test lỗi theo ý muốn.

## Quyết định
Service `payment-sim` cài đặt interface `PaymentProvider` (`create_payment`, `get_payment`, `refund`, webhook kết quả). Provider đầu tiên: `simulated` — cấu hình được tỉ lệ thất bại, độ trễ, kiểu lỗi để test bước bù của saga. Lát cắt 5 thêm `vnpay_sandbox`/`momo_sandbox`; `cod` (thanh toán khi nhận hàng) là provider riêng, phù hợp thị trường Việt Nam.

## Hệ quả
- Không xử lý dữ liệu thẻ thật trong dự án (giảm phạm vi bảo mật).
- Mọi lời gọi tạo/hoàn tiền dùng `Idempotency-Key` (`API_GUIDELINES.md` mục 5).
- Khi demo phải ghi rõ thanh toán là giả lập.
