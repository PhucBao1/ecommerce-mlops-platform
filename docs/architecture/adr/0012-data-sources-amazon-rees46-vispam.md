# ADR-0012: Nguồn dữ liệu — Amazon Reviews 2023 + REES46 + ViSpamReviews, bỏ Tiki

Trạng thái: **Accepted** · Ngày chấp nhận: 13/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án
Liên quan: design doc [data-foundation](../../design/data-foundation.md); ARCHITECTURE_V2 mục 13; [ADR-0001](0001-frontend-nextjs-typescript.md) (giao diện tiếng Việt)

## Bối cảnh
- Dữ liệu Tiki đã crawl không đủ tốt: ~1.744 sản phẩm, hẹp (điện tử/phụ kiện), mỗi sản phẩm một SKU, danh mục một cấp, thuộc tính là một chuỗi lộn xộn, review ít và chứa tên thật người mua.
- Chủ dự án quyết định không crawl thêm.
- REES46 có hành vi theo phiên (xem/thêm giỏ/bớt giỏ/mua) nhưng không có tên, mô tả, review.
- Dự án vẫn muốn sàn **giao diện tiếng Việt** và các bài toán NLP tiếng Việt.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| Giữ Tiki + REES46 (thiết kế cũ) | Văn bản tiếng Việt gốc | Catalog quá nhỏ và bẩn; ánh xạ nhiều-một làm méo hành vi |
| Chỉ REES46 + sinh văn bản bằng LLM | Một nguồn | Mọi văn bản là giả; không có review thật |
| **Amazon Reviews 2023 + REES46 + ViSpamReviews** | Catalog giàu thuộc tính, cây danh mục, biến thể, mua kèm, review thật có `verified_purchase`; hành vi phiên thật; review tiếng Việt thật có nhãn spam | Văn bản sản phẩm tiếng Anh → phải dịch tập con; giấy phép bộ Amazon không ghi trên trang |
| Amazon-M2 (phiên + thuộc tính) | Không cần ghép hành vi với catalog | Không có tiếng Việt, không có review |

## Quyết định
Ba tầng dữ liệu:
1. **Tầng dữ liệu (tiếng Anh, full):** nạp **trọn** ba danh mục Amazon Reviews 2023 — `Electronics`, `Cell_Phones_and_Accessories`, `Home_and_Kitchen` — vào Iceberg cho ML và phân tích.
2. **Tầng catalog (tiếng Việt, tập con 20.000 sản phẩm):** chọn theo `rating_number` có phân tầng theo danh mục; dịch tiêu đề + gạch đầu dòng tính năng sang tiếng Việt; storefront, search, agent chạy trên tầng này.
3. **Tầng NLP tiếng Việt gốc:** ViSpamReviews cho phân loại review spam (fraud) và đánh giá mô hình tiếng Việt.

REES46 giữ vai trò **hành vi theo phiên** (funnel, simulator, mô hình phiên), ánh xạ sang tập con 20.000 sản phẩm.
**Bỏ Tiki:** crawler và các model dbt dựa trên Tiki chuyển sang trạng thái ngừng dùng (xem repo-restructure).

## Hệ quả
- Không còn ánh xạ nhiều-một cho mô hình gợi ý: recsys train trên tương tác thật của chính các sản phẩm đó.
- Văn bản sản phẩm tiếng Việt là **bản dịch máy** — ghi rõ trên giao diện và trong mọi báo cáo; đo chất lượng dịch.
- Không còn dữ liệu crawl có tên thật (bỏ được vấn đề `customer_name` của Tiki).
- Phải viết lại bộ eval agent (đang dựa trên catalog Tiki) và tài liệu chính sách KB (đang là trang chính sách của Tiki).
- **Phải kiểm giấy phép trước khi demo công khai:** trang Amazon Reviews 2023 không ghi giấy phép; ViSpamReviews không ghi giấy phép riêng cho dữ liệu; model dịch VinAI dùng AGPL-3.0 (xem data-foundation mục 7).
