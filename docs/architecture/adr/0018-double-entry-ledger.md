# ADR-0018: Sổ cái bút toán kép đặt trong `payment-sim`

Trạng thái: **Proposed** · Ngày đề xuất: 24/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án (chưa duyệt)
Liên quan: [ledger-and-payout](../../design/ledger-and-payout.md), [ADR-0008](0008-postgres-single-instance-db-per-service.md), [ADR-0009](0009-checkout-saga-orchestration-outbox.md), [ADR-0013](0013-money-in-usd.md)

## Bối cảnh
Lát 3 cần giữ tiền, thu phí, trả tiền người bán và hoàn một phần. Bảng `payments` chỉ có trạng thái, không cho biết tiền đang thuộc về ai.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Cột số dư, cập nhật tại chỗ | Ít code | Không truy được nguồn gốc, lệch không tìm ra |
| Service `ledger` riêng | Tách bạch, dùng được cho nguồn tiền khác | Đổi trạng thái thanh toán và ghi sổ ở hai database, phải chấp nhận trễ và đối soát thêm |
| **Sổ cái trong `payment-sim`** | Ghi sổ cùng transaction với việc đổi trạng thái tiền; không thêm container | `payment-sim` to ra, tên "sim" không còn đúng hẳn |

## Quyết định
- Sổ cái bút toán kép, chỉ thêm, không sửa; tổng mỗi giao dịch bằng 0, do database kiểm.
- Bảng nằm ở `payment_db`, code ở module riêng trong `payment-sim`, để sau này tách ra được.

## Hệ quả
- `payment-sim` nhận thêm event của đơn hàng để biết khi nào nhả tiền và chia cho người bán nào.
- Nếu có nguồn tiền không đi qua `payment-sim`, xem lại phương án service riêng.
