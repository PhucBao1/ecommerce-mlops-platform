# Chân dung người dùng (Personas)

> Trạng thái: Draft · Ngày: 12/12/2026
> Dựa trên: `PRODUCT_RESEARCH.md`, `PRODUCT_RESEARCH_2.md` Phần II. Đây là **persona giả định** cho dự án mô phỏng, chưa phỏng vấn người dùng thật; số liệu hành vi trích từ khảo sát được ghi nguồn trong hai file research.

## P1 — Lan, người mua thường xuyên (buyer)
- 27 tuổi, văn phòng, mua 3–5 đơn/tháng trên điện thoại, nhạy giá, đọc review kỹ.
- **Việc cần làm:** tìm đúng món nhanh bằng ngôn ngữ đời thường ("nồi chiên không dầu nhỏ cho 2 người dưới $60"); so sánh; tin được review.
- **Khó chịu:** kết quả tìm kiếm lệch ý; review giả; phải lọc nhiều lần.
- **Với agent:** chấp nhận để agent gợi ý và bỏ vào giỏ; **chưa** muốn agent tự thanh toán (chế độ 1–3).
- Mặt tiền: `storefront`. Metric liên quan: tỉ lệ tìm kiếm có click, chuyển đổi, thời gian tới giỏ.

## P2 — Minh, người mua ủy quyền (buyer, agent-heavy)
- 34 tuổi, bận, mua lặp lại đồ gia dụng/nhu yếu phẩm.
- **Việc cần làm:** "mua lại như tháng trước nếu giá không tăng quá 10%".
- **Với agent:** dùng chế độ 4 với hạn mức thấp; cần xem lại và hủy được; cần biết agent không bị trả tiền để ưu tiên hàng nào.
- **Giới hạn hiện tại:** "mua lại hằng tháng" cần agent chạy nền khi Minh không đăng nhập — không làm được ở lát 2 (token đổi hết hạn cùng phiên, xem `docs/design/identity-and-auth.md` mục 4.6); lát 2 phục vụ Minh khi đang dùng app, mua định kỳ nằm ở backlog, chưa xếp lát.
- Metric: tỉ lệ đơn do agent tạo bị hủy/đổi trả, số lần user can thiệp.

## P3 — Hùng, người bán nhỏ (seller)
- Chủ shop 1–3 người, ~200 SKU thời trang, không có data analyst.
- **Việc cần làm:** đăng sản phẩm nhanh (mô tả, thuộc tính); biết khi nào sắp hết hàng; đặt giá/khuyến mãi hợp lý; trả lời review.
- **Với agent:** muốn agent soạn sẵn mô tả, đề xuất nhập hàng, nhưng **tự bấm duyệt** mọi thay đổi giá/tồn kho.
- Mặt tiền: `seller`. Metric: thời gian đăng sản phẩm, tỉ lệ hết hàng, tỉ lệ đề xuất của agent được chấp nhận.

## P4 — Trang, nhân viên vận hành (ops)
- Kiểm duyệt review/sản phẩm, xử lý cảnh báo gian lận, theo dõi thí nghiệm.
- **Việc cần làm:** hàng đợi ưu tiên theo rủi ro, lý do mô hình gắn cờ, nút xử lý nhanh; đọc kết quả A/B có cảnh báo SRM/guardrail.
- Mặt tiền: `ops`. Metric: thời gian xử lý mỗi ca, tỉ lệ dương tính giả.

## P5 — Bảo, chủ dự án / ML engineer (internal)
- Cần: bật/tắt nhanh, chi phí thấp, số đo tin được để viết báo cáo/luận văn và demo.
- Ảnh hưởng: `docs/operations/COST.md`, `docs/quality/EVAL_PLAN.md`, data agent.

## Ma trận persona × mặt tiền × lát cắt
| Persona | Mặt tiền | Lát cắt đầu tiên phục vụ |
|---|---|---|
| P1 Lan | storefront | 1 |
| P2 Minh | storefront + agent | 2 |
| P3 Hùng | seller | 3 |
| P4 Trang | ops | 4 |
| P5 Bảo | ops + data agent | 4 |
