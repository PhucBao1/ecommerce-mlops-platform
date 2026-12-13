# Runbook

> Trạng thái: Draft · Ngày: 12/12/2026 · Mỗi cảnh báo trong `slo/SLO.md` phải trỏ tới một mục ở đây.
> Mẫu mỗi mục: Triệu chứng → Kiểm tra → Xử lý → Hậu kiểm.

## RB-01 Checkout lỗi tăng
- **Triệu chứng:** cảnh báo burn rate SLO checkout.
- **Kiểm tra:** Grafana dashboard checkout (tỉ lệ lỗi theo bước saga); Jaeger lọc `service=cart-order status=error`; `payment-sim` có đang cấu hình tỉ lệ lỗi cao không.
- **Xử lý:** đặt lại cấu hình payment-sim; nếu DB `order_db` chậm → kiểm kết nối/khóa; rollback image gần nhất qua workflow deploy.
- **Hậu kiểm:** đơn treo `PENDING` > 15 phút → chạy job đối soát (nhả hàng, hủy).

## RB-02 Outbox tồn đọng
- **Triệu chứng:** số dòng `outbox` chưa gửi tăng; độ trễ > 5 s.
- **Kiểm tra:** relay còn chạy không; Kafka broker sống; Schema Registry trả lỗi tương thích?
- **Xử lý:** khởi động lại relay; nếu lỗi schema → sửa schema, không xóa dòng outbox.

## RB-03 Consumer lag / DLQ tăng
- **Kiểm tra:** Kafka UI consumer group lag; đọc mẫu message trong `.dlq`.
- **Xử lý:** sửa lỗi, phát lại từ DLQ bằng `tools/replay_dlq.py` (cần viết).

## RB-04 Chi phí LLM vượt ngân sách
- **Triệu chứng:** LiteLLM trả 422 `budget_exceeded`; agent báo bận.
- **Kiểm tra:** chi tiêu theo virtual key trên LiteLLM UI.
- **Xử lý:** chuyển alias `chat-default` sang model local/rẻ; không nâng ngân sách nếu chưa rõ nguyên nhân (vòng lặp tool?).

## RB-05 Search chậm
- **Kiểm tra:** độ trễ phần BM25 vs vector; kích thước index; cache hit.
- **Xử lý:** giảm `k` ứng viên vector; làm ấm cache; scale replica.

## RB-06 GPU spot vLLM bị thu hồi
- **Xử lý:** gateway tự đưa replica lỗi vào cooldown và chuyển sang deployment `order` kế tiếp hoặc fallback (ADR-0007, design doc `llm-gateway`); không còn sửa IP trong nginx. Bật lại bằng Terraform phase2, cập nhật biến `VLLM_A/VLLM_B` từ `terraform output`.

## RB-08 Đăng nhập lỗi / JWKS không lấy được
- **Triệu chứng:** 401 hàng loạt; log `ecom_common.auth` báo không tải được JWKS hoặc `iss` không khớp.
- **Kiểm tra:** Keycloak sống không (`auth.localhost`); issuer trong token có trùng `http://auth.localhost/realms/ecom` không (lỗi hostname khi chạy trong Docker); đồng hồ container lệch?
- **Xử lý:** sửa hostname Keycloak / alias DNS; khởi động lại service để làm mới cache JWKS.

## RB-07 Pipeline dbt trễ
- **Kiểm tra:** Airflow DAG run; Great Expectations báo lỗi gì.
- **Xử lý:** chạy lại task; dữ liệu nguồn lỗi → đánh dấu ngày bị ảnh hưởng, không ghi đè Gold.
