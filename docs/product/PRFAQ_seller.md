# PR/FAQ — Seller Center và agent người bán

> Trạng thái: Draft · Ngày: 12/12/2026 · Persona: P3 · Lát cắt: 3

## Thông cáo (giả định)
**Shop nhỏ có trợ lý vận hành: đăng sản phẩm, nhập hàng và đặt khuyến mãi bằng vài câu lệnh**

Chủ shop nhỏ thường tự làm mọi việc: viết mô tả, đoán khi nào nhập hàng, chỉnh giá theo cảm tính. Seller Center mới gợi ý mô tả và thuộc tính từ ảnh và tên sản phẩm, dự báo nhu cầu từng SKU kèm khoảng tin cậy, và đề xuất số lượng nhập.

Agent người bán trả lời câu hỏi như "tuần sau món nào sắp hết?" và soạn sẵn thay đổi — nhưng **mọi thay đổi giá, tồn kho, khuyến mãi đều cần chủ shop duyệt**.

## FAQ khách hàng
**Mô tả do AI viết có sai không?** Mỗi đề xuất có điểm tin cậy; thuộc tính tin cậy thấp được đánh dấu để kiểm tra; người bán sửa trước khi đăng.
**Dự báo dựa vào đâu?** Lịch sử bán (dữ liệu mô phỏng REES46) và mô hình chuỗi thời gian; hiển thị khoảng dự báo thay vì một con số.

## FAQ nội bộ
**Đo thành công?** Thời gian đăng một sản phẩm; tỉ lệ đề xuất được chấp nhận không sửa; tỉ lệ ngày hết hàng; sai số dự báo (WQL/MASE).
**Rủi ro?** Agent đổi giá sai hàng loạt → giới hạn mức đổi mỗi lần, duyệt bắt buộc, nhật ký kiểm toán.
**Phụ thuộc?** catalog, cart-order (tồn kho), enrichment, forecast, agent (persona seller), LLM gateway.
