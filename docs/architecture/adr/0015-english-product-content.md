# ADR-0015: Nội dung sản phẩm giữ tiếng Anh gốc, không dịch máy

Trạng thái: **Accepted** · Ngày chấp nhận: 24/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án
Liên quan: thay phần dịch ở tầng 2 của [ADR-0012](0012-data-sources-amazon-rees46-vispam.md) (phần còn lại của ADR-0012 giữ nguyên); [data-foundation](../../design/data-foundation.md); [search](../../design/search.md)

## Bối cảnh
- ADR-0012 chọn dịch tiêu đề và tính năng của 20.000 sản phẩm sang tiếng Việt.
- Khi chuẩn bị làm (24/12/2026): model dự kiến (VinAI Translate en2vi) yêu cầu đăng nhập và chấp nhận điều khoản trên Hugging Face, giấy phép AGPL-3.0; máy dev không có GPU và chưa có EC2, nên dịch bằng CPU là phần chậm nhất của lát 1.
- Bản dịch máy làm sai lệch thêm một lớp: lỗi dịch ảnh hưởng khớp từ khóa, embedding và thuộc tính, và phải đo riêng.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Dịch máy bằng VinAI Translate (ADR-0012) | Catalog đọc bằng tiếng Việt | Model bị khóa truy cập, AGPL-3.0, chậm trên CPU, có lỗi dịch |
| Dịch bằng Opus-MT | Tải được ngay, Apache-2.0 | Vẫn phải chấm chất lượng và vẫn có lỗi dịch |
| Dịch bằng LLM | Có thể tự nhiên hơn | Tốn tiền theo token |
| **Giữ tiếng Anh gốc** | Dữ liệu đúng nguồn, không tốn tính toán, số sản phẩm không bị tốc độ dịch giới hạn | Người mua thấy nội dung tiếng Anh; truy vấn tiếng Việt phải tìm chéo ngôn ngữ |

## Quyết định
1. Tiêu đề, tính năng, thuộc tính, review Amazon hiển thị **nguyên văn tiếng Anh**. Không có cột `*_vi`, không có nhãn "Bản dịch máy".
2. **Giao diện vẫn tiếng Việt** (nút, nhãn, thông báo, trang thanh toán). Tên danh mục cấp cao có thể có nhãn tiếng Việt viết tay trong file cấu hình.
3. **Tìm kiếm nhận cả tiếng Anh lẫn tiếng Việt** có/không dấu: từ điển Việt → Anh cho nhánh từ khóa, embedding đa ngôn ngữ cho nhánh vector.
4. Tầng NLP tiếng Việt (ViSpamReviews, review người mua viết trên sàn) không đổi.

## Hệ quả
- Bỏ job `catalog_translate`, bảng `catalog_vi`, bài so sánh 200 bản dịch (US-1.14 AC5) và rủi ro giấy phép AGPL.
- Chất lượng tìm chéo ngôn ngữ trở thành rủi ro chính của search: đo riêng nhóm truy vấn tiếng Việt và tiếng Anh.
- Agent (lát 2) đọc dữ liệu tiếng Anh, trả lời tiếng Việt. Lát 3 (`catalog-enrichment`) còn giả định đầu ra tiếng Việt: xem lại khi bắt đầu lát đó.
- Muốn có bản tiếng Việt sau này: thêm bảng bản dịch riêng, không đổi khóa sản phẩm.
