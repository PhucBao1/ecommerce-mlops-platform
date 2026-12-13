# PR/FAQ — Ops Console: kiểm duyệt, gian lận, thí nghiệm, data agent

> Trạng thái: Draft · Ngày: 12/12/2026 · Persona: P4, P5 · Lát cắt: 4

## Thông cáo (giả định)
**Một màn hình cho đội vận hành: hàng đợi rủi ro, kết quả A/B đáng tin và hỏi dữ liệu bằng tiếng Việt**

Ops Console gom review và sản phẩm bị mô hình gắn cờ vào hàng đợi xếp theo rủi ro, kèm lý do. Trang thí nghiệm tự kiểm tra lệch tỉ lệ mẫu (SRM) và metric bảo vệ trước khi hiện kết luận. Data agent trả lời câu như "doanh thu theo danh mục tuần trước" bằng SQL trên kho dữ liệu, hiển thị câu SQL để kiểm tra.

## FAQ nội bộ
**Vì sao kiểm SRM?** Kết quả A/B bị lệch mẫu thì không tin được; Microsoft báo cáo khoảng 6% thí nghiệm gặp SRM (PRODUCT_RESEARCH_2 Phần I).
**Data agent có sửa dữ liệu được không?** Không — chỉ quyền đọc trên schema Gold, giới hạn số dòng và thời gian chạy.
**Đo thành công?** Thời gian xử lý mỗi ca; precision của hàng đợi gian lận; tỉ lệ câu hỏi data agent trả lời đúng trên bộ câu hỏi kiểm thử.
**Phụ thuộc?** review, fraud, experiment, dbt Gold, agent (persona data).
