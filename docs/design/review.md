# Design doc: review

Trạng thái: Implemented (phần lát 1), Draft (kiểm duyệt, lát 4) · Ngày: 12/12/2026 · Lát cắt: 1 (gửi/hiển thị), 4 (kiểm duyệt) · Service: review, nlp
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [events-and-outbox](events-and-outbox.md) (chuyển `new_reviews`), [data-foundation](data-foundation.md) mục 7, [catalog](catalog.md) mục 4.5, [DATA_PRIVACY](../security/DATA_PRIVACY.md)

## 1. Bối cảnh và phạm vi
- Hiện tại: producer FastAPI (`streaming/producer`) nhận review và gửi topic `new_reviews`; consumer `stream.py` gọi PhoBERT, đẩy Feast (`recent_sentiment_score`, `last_commented_product_id`), recsys dùng để chỉnh điểm. Không có nơi lưu review làm nguồn sự thật, không có kiểm tra "đã mua".
- Review ban đầu lấy từ Amazon Reviews 2023 (ADR-0012): tiếng Anh, có `verified_purchase`, `helpful_vote`, không có tên người viết (chỉ `user_id` mờ).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** service sở hữu review; chỉ người đã nhận hàng mới viết được (đánh dấu "đã mua"); giữ pipeline sentiment → Feast → recsys; chuyển sang topic chuẩn.
- **Không phải:** kiểm duyệt và phát hiện review giả (lát 4, `fraud-detection`); ảnh trong review.

## 3. Sản phẩm (lớp 1)
- PDP: phân bố sao và danh sách review, lọc theo sao, sắp theo lượt hữu ích (API có thêm lọc "đã mua" và sắp mới nhất, giao diện chưa dùng). Phân bố sao tính trên review đang hiển thị (tối đa 50/sản phẩm từ Amazon) và ghi rõ như vậy; điểm ở đầu trang là của catalog, tính trên toàn bộ đánh giá Amazon cộng review mới.
- Sau khi đơn `DELIVERED`: nút "Viết đánh giá" cho từng sản phẩm.
- Metric: tỉ lệ đơn được đánh giá, phân bố cảm xúc theo danh mục.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`review_db`)
`reviews(id, product_id, user_id, order_id NULL, rating, title, content, language{en|vi}, is_verified_purchase, helpful_votes, source{amazon_import|native}, display_name, sentiment_score NULL, status{PUBLISHED|PENDING|HIDDEN}, created_at)`, UNIQUE `(user_id, product_id, order_id)`; `outbox`. Có thêm `sentiment_model` để biết điểm do model nào chấm.

### 4.2 Nạp review Amazon
`make seed` chạy module importer của service review, đọc `data/dev/reviews.parquet` do `make sample` sinh (ADR-0016): 930.849 review, chạy lại không nhân đôi. Với các sản phẩm trong tập con 20.000: mỗi sản phẩm tối đa 50 review (ưu tiên `helpful_vote` cao và gần nhất) → `source=amazon_import`, `language=en`, `display_name="Khách hàng #<4 ký tự>"`, `is_verified_purchase = verified_purchase`. Hiển thị nguyên văn tiếng Anh (ADR-0015). Lọc che SĐT/email. Không phát event cho dữ liệu import (sentiment cho import chưa tính; nếu cần thì suy từ số sao).

### 4.3 API
| Endpoint | Ghi chú |
|---|---|
| `GET /v1/products/{id}/reviews?rating=&verified=&sort=&page_token=` | Công khai |
| `GET /v1/products/{id}/reviews/summary` | Trung bình, đếm theo sao |
| `POST /v1/reviews` | `buyer`; body `order_id, product_id, rating, content`; kiểm với cart-order qua `GET /v1/internal/orders/{id}/items` (service account): đơn của user, trạng thái `DELIVERED`, có sản phẩm → `is_verified_purchase=true`. Agent **không** được viết review thay user (từ chối `azp=agent-*`). Đơn của người khác trả 404 như đơn không có. Lỗi: `NOT_PURCHASED` 403, `NOT_DELIVERED` 409, `ALREADY_REVIEWED` 409, `RATE_LIMITED` 429 |
| `GET /v1/reviews/mine?order_id=` | Đánh giá của chính mình trong một đơn, để biết sản phẩm nào còn viết được |
| `PATCH /v1/internal/reviews/{id}/sentiment` | Chỉ `svc-nlp` |

### 4.4 Luồng sentiment
**Từ lát 4** sentiment đổi sang tiêu thụ `review.review.moderated.v1` để review rủi ro cao không vào sentiment/Feast (fraud-detection 4.1). Lát 1–3: `review.review.submitted.v1` (outbox) → `nlp_api.review_worker` (container `sentiment-worker`, khử trùng bằng Redis) chấm điểm rồi `PATCH` về review bằng service account. Catalog tiêu thụ cùng event để cập nhật điểm sao; recommendation loại sản phẩm bị chấm 1–2 sao khỏi gợi ý của người đó.

**Khác bản nháp:** worker này không đẩy Feast. Đặc trưng `recent_sentiment_score` chỉ phục vụ `/recommend` cũ, và `stream_consumer` cũ vẫn lo việc đó tới khi gỡ ở cuối lát 2.

## 5. ML/AI (lớp 3)
- **Tiếng Việt có dấu:** PhoBERT công khai `wonrax/phobert-base-vietnamese-sentiment` (MIT, ghim commit và sha256 trong `services/nlp/Dockerfile.worker`) vì model ONNX cũ không còn. Điểm = P(tích cực) − P(tiêu cực), trong [−1, 1].
- **Tiếng Anh và tiếng Việt không dấu:** suy từ số sao, `sentiment_model = "rating"`. Trên 18 câu tự soạn (`tools/scripts/check_sentiment.py`), model đúng chiều 18/18 câu có dấu nhưng chỉ 10/18 khi bỏ dấu. Bộ câu này rất nhỏ và do máy soạn, chỉ đủ để quyết định như trên, chưa phải đánh giá chất lượng model.
- Chưa làm: đánh giá trên dữ liệu tiếng Việt thật (ViSpamReviews cho nhiệm vụ spam ở lát 4).
- Rating đi kèm review là nhãn yếu cho sentiment (rating ↔ cảm xúc).

## 6. Vận hành (lớp 4)
- Producer cũ phát song song `new_reviews` tới hết lát 2 (events-and-outbox mục 4.5).
- Metric: độ trễ review → có sentiment, DLQ sentiment.

## 7. Bảo mật và quyền riêng tư
- Không hiển thị `user_id` Amazon; review native cũng hiện "Khách hàng #xxxx" suy từ mã băm của user. SĐT, email, link trong nội dung bị che trước khi lưu và trước khi vào event.
- Giới hạn: 1 review / sản phẩm / đơn; rate limit tạo review; độ dài ≤ 5.000 ký tự (theo `schemas.py`).

## 8. Phương án đã cân nhắc
- Giữ producer hiện tại làm API review: loại — không có DB nguồn sự thật, không kiểm "đã mua".

## 9. Câu hỏi mở
- Bấm "hữu ích": lát 4, cùng kiểm duyệt. Lát 1 chỉ hiển thị số vote có sẵn của Amazon.

## 10. Nguồn
[data-foundation](data-foundation.md) · Code: `streaming/producer/*`, `streaming/consumer/stream.py`, `nlp_api/review_worker.py`, `services/review`.

Cách làm của công ty: [Amazon — tính điểm sao](https://www.aboutamazon.com/news/retail/amazon-customer-reviews-star-ratings) 📗 (có trọng số, không phải trung bình cộng như ở đây) · [Amazon — phát hiện đánh giá giả](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon) 📗 (kiểm trước khi đăng). So sánh: [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 7.
