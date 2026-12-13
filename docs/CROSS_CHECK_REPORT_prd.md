# Báo cáo đối chiếu — PRD

> Trạng thái: Final · Ngày: 12/12/2026 · Phạm vi: 6 PRD (`docs/product/prd/slice-0..5.md`), mẫu PRD, liên kết hai chiều với 29 design doc

## 1. Lý do bổ sung
`DOCUMENTATION_PLAN.md` đã đặt PRD cho từng tính năng lớn (mẫu Atlassian, mục 4.2) nhưng các đợt trước bỏ qua, đi thẳng từ PR/FAQ sang design doc. Phần còn thiếu là **user story kèm tiêu chí chấp nhận kiểm được**, mức ưu tiên, danh sách "không làm" — cần cho việc viết test (Claude Code) và cho chương phân tích yêu cầu của luận văn.
Điều chỉnh so với kế hoạch: **một PRD mỗi lát cắt** thay vì mỗi tính năng (ít file hơn, khớp ROADMAP); nội dung kỹ thuật không chép lại mà trỏ sang design doc.

## 2. Nội dung
| PRD | Số story | Bắt buộc / Nên có |
|---|---|---|
| Lát 0 — Nền tảng | 10 | 8 / 2 |
| Lát 1 — Mua hàng cơ bản | 14 | 12 / 2 |
| Lát 2 — Agent mua sắm v2 | 12 | 10 / 2 |
| Lát 3 — Seller Center | 11 | 9 / 2 |
| Lát 4 — Ops Console | 8 | 7 / 1 |
| Lát 5 — Mở rộng | 9 | 6 / 3 |
| **Tổng** | **64** | |
Mỗi story có mã `US-<lát>.<k>`, persona (P1–P5), ưu tiên, design doc liên quan, và ≥ 1 tiêu chí dạng "Cho trước … Khi … Thì …". Các con số trong tiêu chí lấy từ design doc/SLO (ví dụ TTL giữ hàng 15 phút, duyệt hết hạn 10 phút, mã IPN của VNPay); ngưỡng chưa đo được ghi *đề xuất*.

## 3. Mâu thuẫn tìm được khi viết
| # | Mâu thuẫn | Giữa | Quyết định |
|---|---|---|---|
| M37 | "Mua định kỳ khi user vắng mặt" được ghi là "để lát 5" ở identity-and-auth, PERSONAS, PRD lát 2 — nhưng lát 5 (ROADMAP, PRD lát 5) không có tính năng này và chưa có design doc | identity-and-auth, PERSONAS, PRD lát 2 ↔ ROADMAP, PRD lát 5 | Đổi thành **backlog, chưa xếp lát** ở mọi nơi |
| M38 | Design doc chưa trỏ về PRD (mẫu design doc trong DOCUMENTATION_PLAN có trường "Link PRD") | 29 design doc ↔ DOCUMENTATION_PLAN | Thêm link "PRD lát N" vào dòng "Liên quan" của mọi design doc; ROADMAP có link PRD mỗi lát |
| M39 | Guest checkout: nghiên cứu khuyên có, thiết kế chưa làm | PRD lát 1 ↔ storefront-ui | Giữ quyết định cũ, đưa vào "Câu hỏi còn mở" của PRD lát 1 để chủ dự án chốt |

## 4. Kiểm tra tự động
Thêm nhóm kiểm thứ 9 (`prd`) vào `scripts/check_docs.py`: định dạng tiêu đề story, ID duy nhất và đúng lát, persona có trong PERSONAS, design doc tồn tại, mỗi story có tiêu chí Given/When/Then, mỗi design doc của lát có ít nhất một story trỏ tới, design doc trỏ ngược về PRD.

| Lần chạy | Kết quả |
|---|---|
| Sau khi viết 6 PRD | 0 lỗi, 29 cảnh báo: design doc chưa trỏ ngược về PRD (M38) |
| Thử ngược (bản sao cài lỗi: design doc sai tên, ID trùng, tiêu chí sai dạng, persona P9) | Bắt đủ cả 4 loại lỗi |
| Sau khi thêm liên kết ngược và báo cáo | **0 lỗi, 0 cảnh báo** |

## 5. Giới hạn
- Tiêu chí chấp nhận viết từ thiết kế, chưa qua người dùng thật; một số ngưỡng (ví dụ US-1.1 AC2) là đề xuất, chỉnh sau khi đo.
- Script kiểm cấu trúc, không kiểm nghĩa: một tiêu chí đúng định dạng vẫn có thể mâu thuẫn với design doc — phần này dựa vào đọc chéo.
