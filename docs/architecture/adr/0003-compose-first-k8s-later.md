# ADR-0003: Triển khai bằng Docker Compose trước, thiết kế sẵn cho Kubernetes

Trạng thái: **Accepted** · Ngày chấp nhận: 12/12/2026 · Phiên bản: 1
Liên quan: ARCHITECTURE_V2 mục 16; `docs/operations/COST.md`

## Bối cảnh
- Hiện chạy Docker Compose (5 file) local và trên EC2 qua Terraform; ngân sách: bật cloud khi cần demo.
- Muốn có đường lên k8s sau này mà không phải viết lại.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Chỉ Compose | Rẻ, đơn giản | Không học/không chứng minh được k8s |
| k8s ngay (k3s/EKS) | Giống production | Tốn công và tiền khi chưa có service nào |
| **Compose trước, k8s sau** | Rẻ bây giờ, không khóa đường sau | Phải tuân thủ quy tắc 12-factor ngay từ đầu |

## Quyết định
Compose theo **profile** (core, commerce, ai, data, obs, llm-local, frontend) cho tới hết lát cắt 4. Mọi service tuân thủ ngay: cấu hình qua biến môi trường, `/health` + `/ready`, không ghi dữ liệu quan trọng ra đĩa cục bộ, migration chạy như job riêng, image không chứa model lớn. Lát cắt 5: k3s trên EC2.

## Hệ quả
- Gộp 5 file compose hiện có, sửa xung đột cổng 3000 (Grafana/Metabase/Next.js) — expose qua reverse proxy (ADR-0006).
- CI build image theo service (REFACTOR_PLAN GĐ 4).
