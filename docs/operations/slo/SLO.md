# Mục tiêu mức dịch vụ (SLO)

> Trạng thái: Draft · Ngày: 12/12/2026 · Mẫu: Google SRE SLO document (DOCUMENTATION_PLAN mẫu số 5)
> Cửa sổ: 28 ngày cuộn. Đo bằng Prometheus (đã có `/metrics`). Đây là mục tiêu cho môi trường demo, chọn để có ý nghĩa đo lường chứ không phải cam kết thương mại.

| Hành trình | SLI | SLO | Error budget (28 ngày) |
|---|---|---|---|
| Tìm kiếm | Tỉ lệ request `GET /v1/search` trả 2xx/4xx trong < 300 ms | 99% | 1% |
| Trang sản phẩm | p95 thời gian render phía server < 1 s | 95% số cửa sổ 5 phút | |
| Gợi ý | `POST /v1/recommendations` < 150 ms và không lỗi 5xx | 99% | 1% |
| Checkout | `POST /v1/checkout` thành công (không tính hết hàng/thanh toán bị từ chối do giả lập) | 99,5% | 0,5% |
| Checkout độ trễ | p95 < 1,5 s | 95% số cửa sổ 5 phút | |
| Agent token đầu tiên | Thời gian tới token đầu < 3 s (model API) | 95% | 5% |
| Pipeline dữ liệu | dbt Gold cập nhật trước 07:00 | 95% số ngày | |
| Event | Độ trễ outbox → Kafka < 5 s | 99% | |
| Thông báo bắt buộc | "Agent đã đặt đơn" hiển thị < 10 s sau event | 99% | |
| Chấm rủi ro review | Từ event tới điểm < 5 s (p95) | 95% số cửa sổ 5 phút | |

## Chính sách error budget
- Còn < 25% ngân sách: ưu tiên sửa độ tin cậy trước tính năng mới của service đó.
- Hết ngân sách: dừng triển khai tính năng cho service đó tới khi hồi phục; ghi postmortem nếu một sự cố tiêu > 20%.

## Cảnh báo
Cảnh báo theo tốc độ đốt ngân sách (burn rate) 2 cửa sổ: nhanh (1 h, hệ số 14,4) và chậm (6 h, hệ số 6). Runbook ở `RUNBOOKS.md`.
