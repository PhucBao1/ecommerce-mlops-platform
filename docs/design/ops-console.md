# Design doc: ops-console

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 4 · Service: ops (Next.js), review, fraud, experiment, agent (persona data)
Liên quan: [PRD lát 4](../product/prd/slice-4.md), [PRFAQ_ops](../product/PRFAQ_ops.md), [PERSONAS](../product/PERSONAS.md) (P4, P5), [fraud-detection](fraud-detection.md), [data-agent](data-agent.md), [tracking-and-experiment](tracking-and-experiment.md), [frontend-foundation](frontend-foundation.md), [DESIGN_SYSTEM](../ui/DESIGN_SYSTEM.md)

## 1. Bối cảnh và phạm vi
Hiện chỉ có Streamlit cho demo và Grafana/Metabase cho số liệu. Ops (P4) cần một nơi xử lý ca kiểm duyệt, xem thí nghiệm có kiểm SRM, và hỏi dữ liệu. Lát 4 dựng app `ops` thay vai trò nội bộ của Streamlit.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** hàng đợi xử lý nhanh; kết quả thí nghiệm không bị đọc sai; mọi quyết định của ops có nhật ký.
- **Không phải:** thay Grafana (vận hành hệ thống) hay Metabase (BI tự do).

## 3. Sản phẩm (lớp 1)
| Trang | Nội dung |
|---|---|
| Hàng đợi kiểm duyệt | Review và sản phẩm bị gắn cờ, xếp theo điểm rủi ro; lý do (đặc trưng đóng góp); xem nhanh lịch sử tài khoản; phím tắt Giữ / Ẩn / Đánh dấu |
| Đơn bất thường | Danh sách cờ từ fraud (chỉ xem và ghi chú ở lát 4) |
| Thí nghiệm | Danh sách thí nghiệm, trạng thái; trang kết quả: **cảnh báo SRM và guardrail hiện trước**, rồi metric chính có khoảng tin cậy, số ngày chạy, quyết định theo `decision_rule` |
| Hỏi dữ liệu | data-agent |
| Dữ liệu cá nhân | Xử lý yêu cầu xuất/xóa dữ liệu (DATA_PRIVACY mục 2) — chỉ `admin` |
Metric: thời gian xử lý mỗi ca, số ca tồn, tỉ lệ ops đảo quyết định của mô hình.

## 4. Kỹ thuật (lớp 2)
- App `ops` (frontend-foundation), route `ops.localhost`, vai trò `ops`/`admin`.
- API mới:
  - review: `GET /v1/ops/moderation-queue`, `POST /v1/ops/reviews/{id}:decide` (`keep|hide|flag_account`, lý do) → phát `review.review.moderated.v1`.
  - experiment: `GET /v1/ops/experiments`, `GET /v1/ops/experiments/{id}/results` (đọc từ `gold_experiment_results`).
  - identity: `POST /v1/ops/privacy-requests/{id}:fulfill` (admin).
- Nhật ký: bảng `ops_audit_log` ở mỗi service ghi `actor`, hành động, lý do; không xóa.
- Quyết định của ops là nhãn cho fraud (fraud-detection 4.3).

## 5. ML/AI (lớp 3)
Hiển thị giải thích mô hình fraud (top đặc trưng). Thu nhãn từ quyết định ops. Data agent như doc riêng.

## 6. Vận hành (lớp 4)
- Cảnh báo khi số ca tồn > dung lượng xử lý 1 ngày.
- Trang thí nghiệm đọc bảng Gold → ghi rõ thời điểm cập nhật.

## 7. Bảo mật và quyền riêng tư
- Chỉ `ops`/`admin`; mọi thao tác có nhật ký; xem chi tiết tài khoản ghi log truy cập.
- Không hiển thị email/SĐT trong hàng đợi; chỉ ID và chỉ số hành vi.

## 8. Phương án đã cân nhắc
- Dùng Metabase cho trang thí nghiệm: không ép được "SRM trước, kết quả sau"; không có thao tác xử lý.

## 9. Câu hỏi mở
- Giữ Streamlit hay bỏ hẳn khi `ops` xong? Đề xuất: bỏ ở cuối lát 4.

## 10. Nguồn
Dựa trên các doc liên quan trong dự án; không research thêm cho doc này.
