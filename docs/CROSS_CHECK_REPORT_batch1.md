# Báo cáo đối chiếu — Đợt 1 (tài liệu nền)

> Trạng thái: Final · Ngày: 12/12/2026 · Phạm vi: 44 file Markdown (5 file research/plan ở gốc + `docs/`)
> Cách làm: 3 lớp — (1) mỗi tài liệu ghi rõ dựa trên mục nào của tài liệu khác; (2) `scripts/check_docs.py`; (3) đọc chéo bằng mắt.

## 1. Kết quả kiểm tra tự động

| Lần chạy | Lỗi | Cảnh báo |
|---|---|---|
| Trước khi sửa | 17 | 1 |
| Sau khi sửa | **0** | 0 |

Lệnh: `python scripts/check_docs.py` (thoát mã 1 nếu có lỗi → dùng được trong CI).

### Lỗi tìm được và cách sửa
| # | Kiểm tra | Lỗi | Sửa |
|---|---|---|---|
| 1 | services | `enrichment` có trong ROADMAP nhưng không có trong danh mục service của ARCHITECTURE_V2 | Thêm dòng `enrichment` (lát 3) vào ARCHITECTURE_V2 mục 4 |
| 2 | services | `notification`: kiến trúc ghi lát 2, ROADMAP ghi lát 1 | Theo kiến trúc: chuyển sang lát 2 trong ROADMAP (notification phục vụ đề xuất agent chờ duyệt) |
| 3–6 | events | ARCHITECTURE_V2 mục 11 dùng tên tracking khác TRACKING_PLAN (`track.search.result_clicked`, `track.cart.item_added`, `track.recommendation.impression`) | TRACKING_PLAN là nguồn sự thật; mục 11 đổi thành bảng tóm tắt trỏ về TRACKING_PLAN với tên chuẩn |
| 7 | events | `search.query.served` không có trong danh mục event | Thêm `search.query.served.v1` vào EVENT_GUIDELINES |
| 8 | events | DATA_PRIVACY dùng `identity.user.deleted` chưa đăng ký | Thêm `identity.user.deleted.v1` (lát 4) vào danh mục |
| 9–13 | events | 5 tên event chỉ có 2 phần: `review.submitted`, `review.moderated`, `fraud.flagged`, `experiment.exposure`, `agent.feedback` | Đổi theo chuẩn `<domain>.<entity>.<event>.v<n>`: `review.review.submitted.v1`, `review.review.moderated.v1`, `fraud.risk.flagged.v1`, `experiment.exposure.logged.v1`, `agent.feedback.given.v1`; thêm event mới vào danh mục |
| 14–16 | glossary | "tracking ingest" (có dấu cách) ở 3 file | Đổi thành `tracking-ingest` |
| 17 | glossary | ARCHITECTURE_V2 trỏ tới `THREAT_MODEL.md` không tồn tại (đã tách thành 2 file) | Đổi thành link tới `THREAT_MODEL_checkout.md` và `THREAT_MODEL_agent.md` |
| W1 | header | DOCUMENTATION_PLAN thiếu dòng trạng thái | Thêm |

## 2. Mâu thuẫn tìm được khi đọc chéo (script không bắt được)

| # | Mâu thuẫn | Giữa | Quyết định |
|---|---|---|---|
| M1 | Nơi lưu secret trên AWS: Secrets Manager hay SSM Parameter Store | ARCHITECTURE_V2 mục 10 ↔ SECRETS_AND_ACCESS | Theo kiến trúc và Terraform hiện có (`secrets.tf`): **Secrets Manager** |
| M2 | Uplift/khuyến mãi ở lát 3 hay lát 5 | ARCHITECTURE_V2 mục 20 ↔ ROADMAP | Theo kiến trúc: **lát 3**; lát 5 thay bằng API cho agent bên ngoài |
| M3 | Experiment service: kiến trúc lát 0 ghi "experiment tối thiểu", ROADMAP chỉ ghi lát 1 | ARCHITECTURE_V2 ↔ ROADMAP | Ghi "1 (tối thiểu ở 0)" ở cả hai |
| M4 | ARCHITECTURE_V2 mục 21 liệt kê Auth.js cho IdP và Kong cho proxy, nhưng ADR-0005/0006 không xét | ARCHITECTURE_V2 ↔ ADR | Thêm hai phương án vào bảng ADR, ghi rõ *chưa research* |
| M5 | Thuộc tính `ranker_version`, `model_version` có ở kiến trúc nhưng thiếu ở TRACKING_PLAN; thiếu event bớt khỏi giỏ | ARCHITECTURE_V2 ↔ TRACKING_PLAN | Bổ sung vào TRACKING_PLAN |
| M6 | ARCHITECTURE_V2 vẫn ghi Keycloak/Traefik là "chưa research" và proxy "Traefik hoặc Nginx" | ARCHITECTURE_V2 ↔ ADR | Cập nhật mục 10, 16, 21, 25 trỏ về ADR |
| M7 | Danh mục event của EVENT_GUIDELINES chỉ ghi "lát 0–2" trong khi kiến trúc có event lát 4 | EVENT_GUIDELINES ↔ ARCHITECTURE_V2 | Đổi thành danh mục đầy đủ |

## 3. Chưa kiểm được / giới hạn
- **Anchor trong link** (`#muc-x`) chưa kiểm — slug tiếng Việt của GitHub khó tái tạo chính xác; mục lục ARCHITECTURE_V2 đã sửa tay.
- **Cú pháp Mermaid** chưa render thử (4 khối trong ARCHITECTURE_V2, 1 khối mỗi threat model); xem lại trên GitHub.
- Script kiểm theo mẫu chữ, không hiểu nghĩa: hai tài liệu có thể dùng cùng tên mà nói khác nhau về nội dung. Lớp 3 (đọc chéo) bù phần này nhưng không đảm bảo đầy đủ.
- Các file research ở gốc (PRODUCT_RESEARCH…) được miễn lỗi thuật ngữ/event (chỉ cảnh báo) vì viết trước GLOSSARY.

## 4. Những gì còn là đề xuất chưa research
ADR-0010 (pnpm/Turborepo), DESIGN_SYSTEM (shadcn/ui, phông), SLO (con số khởi đầu), TEST_STRATEGY (công cụ), Auth.js và Kong trong ADR. Mỗi mục được kiểm chứng ở design doc tương ứng trong đợt 2.
