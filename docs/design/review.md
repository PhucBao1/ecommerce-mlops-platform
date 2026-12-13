# Design doc: review

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 1 (gửi/hiển thị), 4 (kiểm duyệt) · Service: review, nlp
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [events-and-outbox](events-and-outbox.md) (chuyển `new_reviews`), [data-foundation](data-foundation.md) mục 7, [catalog](catalog.md) mục 4.5, [DATA_PRIVACY](../security/DATA_PRIVACY.md)

## 1. Bối cảnh và phạm vi
- Hiện tại: producer FastAPI (`streaming/producer`) nhận review và gửi topic `new_reviews`; consumer `stream.py` gọi PhoBERT, đẩy Feast (`recent_sentiment_score`, `last_commented_product_id`), recsys dùng để chỉnh điểm. Không có nơi lưu review làm nguồn sự thật, không có kiểm tra "đã mua".
- Review ban đầu lấy từ Amazon Reviews 2023 (ADR-0012): tiếng Anh, có `verified_purchase`, `helpful_vote`, không có tên người viết (chỉ `user_id` mờ).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** service sở hữu review; chỉ người đã nhận hàng mới viết được (đánh dấu "đã mua"); giữ pipeline sentiment → Feast → recsys; chuyển sang topic chuẩn.
- **Không phải:** kiểm duyệt và phát hiện review giả (lát 4, `fraud-detection`); ảnh trong review.

## 3. Sản phẩm (lớp 1)
- PDP: điểm trung bình, phân bố sao, danh sách review (lọc theo sao, "đã mua"), sắp xếp mới nhất/hữu ích.
- Sau khi đơn `DELIVERED`: nút "Viết đánh giá" cho từng sản phẩm.
- Metric: tỉ lệ đơn được đánh giá, phân bố cảm xúc theo danh mục.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`review_db`)
`reviews(id, product_id, user_id, order_id NULL, rating, title, content, content_vi NULL, language{en|vi}, is_verified_purchase, helpful_votes, source{amazon_import|native}, display_name, sentiment_score NULL, status{PUBLISHED|PENDING|HIDDEN}, created_at)`, UNIQUE `(user_id, product_id, order_id)`; `outbox`.

### 4.2 Nạp review Amazon
Từ `silver.reviews` cho các sản phẩm trong tập con 20.000: mỗi sản phẩm tối đa 50 review (ưu tiên `helpful_vote` cao và gần nhất) → `source=amazon_import`, `language=en`, `display_name="Khách hàng #<4 ký tự>"`, `is_verified_purchase = verified_purchase`. Dịch 5 review hữu ích nhất mỗi sản phẩm sang tiếng Việt (`content_vi`, cùng job dịch của data-foundation) để hiển thị; còn lại hiển thị bản gốc kèm nút dịch. Lọc che SĐT/email. Không phát event cho dữ liệu import (sentiment cho import tính bằng job batch).

### 4.3 API
| Endpoint | Ghi chú |
|---|---|
| `GET /v1/products/{id}/reviews?rating=&verified=&sort=&page_token=` | Công khai |
| `GET /v1/products/{id}/reviews/summary` | Trung bình, đếm theo sao |
| `POST /v1/reviews` | `buyer`; body `order_id, product_id, rating, content`; kiểm với cart-order qua `GET /v1/internal/orders/{id}/items` (service account): đơn của user, trạng thái `DELIVERED`, có sản phẩm → `is_verified_purchase=true`. Agent **không** được viết review thay user (từ chối `azp=agent-*`) |

### 4.4 Luồng sentiment
**Từ lát 4** sentiment đổi sang tiêu thụ `review.review.moderated.v1` để review rủi ro cao không vào sentiment/Feast (fraud-detection 4.1). Lát 1–3: `review.review.submitted.v1` (outbox) → consumer sentiment (refactor từ `stream.py`, đổi topic, thêm khử trùng `processed_events`) gọi nlp → cập nhật Feast như cũ và `PATCH` `sentiment_score` về review service (service account). Catalog tiêu thụ cùng event để cập nhật điểm sao.

## 5. ML/AI (lớp 3)
- Sentiment theo ngôn ngữ: review tiếng Việt (viết trên sàn) → PhoBERT ONNX như cũ; review tiếng Anh nhập từ Amazon → mô hình tiếng Anh/đa ngôn ngữ (*chưa chọn, chưa research*) hoặc tạm dùng nhãn suy từ rating. Không chạy PhoBERT trên bản dịch máy.
- Đánh giá PhoBERT trên dữ liệu tiếng Việt thật (bộ kiểm thử hiện có + ViSpamReviews cho nhiệm vụ spam).
- Rating đi kèm review là nhãn yếu cho sentiment (rating ↔ cảm xúc).

## 6. Vận hành (lớp 4)
- Producer cũ phát song song `new_reviews` tới hết lát 2 (events-and-outbox mục 4.5).
- Metric: độ trễ review → có sentiment, DLQ sentiment.

## 7. Bảo mật và quyền riêng tư
- Không hiển thị `user_id` Amazon; review native hiển thị tên rút gọn do user chọn. Bản dịch review có nhãn "Bản dịch máy".
- Giới hạn: 1 review / sản phẩm / đơn; rate limit tạo review; độ dài ≤ 5.000 ký tự (theo `schemas.py`).

## 8. Phương án đã cân nhắc
- Giữ producer hiện tại làm API review: loại — không có DB nguồn sự thật, không kiểm "đã mua".

## 9. Câu hỏi mở
- Tiêu chí "hữu ích" (vote) có làm ở lát 1 không? Đề xuất: lát 4 cùng kiểm duyệt.

## 10. Nguồn
[data-foundation](data-foundation.md) · Code: `streaming/producer/*`, `streaming/consumer/stream.py`, `nlp_api/phobert_api.py`.
