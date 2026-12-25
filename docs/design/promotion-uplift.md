# Design doc: promotion-uplift

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 3 · Service: cart-order (mã giảm giá), forecast (mô hình uplift), experiment
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [tracking-and-experiment](tracking-and-experiment.md), [checkout-saga](checkout-saga.md), [seller-center](seller-center.md), [demand-forecast](demand-forecast.md), [data-foundation](data-foundation.md), [PRODUCT_RESEARCH mục 6](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Câu hỏi sản phẩm: **phát mã giảm giá cho ai** để tăng doanh thu thật mà không tặng tiền cho người vốn sẽ mua. Nghiên cứu Segment Discovery của Amazon (PRODUCT_RESEARCH mục 6) cho thấy nhắm theo xác suất mua có thể phản tác dụng; cách làm là ước lượng hiệu ứng riêng từng khách (uplift/CATE) rồi chọn trong ràng buộc ngân sách, kiểm offline bằng log thí nghiệm ngẫu nhiên và xác nhận bằng A/B.
**Uplift cần dữ liệu có phân nhóm ngẫu nhiên.** REES46 không có → doc này thiết kế cách tạo dữ liệu đó trong dự án.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** mã giảm giá chạy thật trong checkout; chiến dịch phát mã **ngẫu nhiên** qua experiment service tạo dữ liệu huấn luyện; mô hình uplift xếp hạng khách; chính sách nhắm theo ngân sách được kiểm bằng A/B.
- **Không phải:** tối ưu giá động; khuyến mãi phức tạp (mua X tặng Y, combo).

## 3. Sản phẩm (lớp 1)
- Người bán tạo mã (phần trăm hoặc số tiền, đơn tối thiểu, hạn dùng, số lượt).
- "Nhắm khách thông minh": người bán nhập ngân sách → hệ thống đề xuất nhóm khách có uplift cao nhất, ước tính doanh thu tăng thêm (có khoảng), người bán duyệt.
- Người mua thấy mã trong trang "Ưu đãi của tôi" và áp ở checkout.
- Metric: doanh thu tăng thêm trên mỗi đồng giảm giá (iROI), tỉ lệ dùng mã.

## 4. Kỹ thuật (lớp 2)
### 4.1 Mã giảm giá (cart-order)
`coupons(id, seller_id, code, kind{percent|amount}, value, min_order_cents, max_discount_cents, starts_at, ends_at, max_redemptions, redeemed_count)`, `coupon_redemptions(order_id, coupon_id, user_id, discount_cents, released_at)`; `orders.coupon_id`. `coupon_grants(coupon_id, user_id, granted_at, experiment_id, variant)` thêm cùng chiến dịch phát mã (4.2).
- **Ai chịu tiền giảm:** shop tạo mã. Mã chỉ giảm hàng của shop đó; phí sàn tính trên tiền khách thật trả.
- **Kiểm mã** trước transaction: `COUPON_NOT_FOUND` (kể cả chưa tới ngày), `COUPON_EXPIRED`, `COUPON_EXHAUSTED`, `COUPON_ALREADY_USED`, `COUPON_NOT_APPLICABLE`, `COUPON_MIN_ORDER`. Điều kiện của mã không sửa được sau khi tạo, chỉ dừng được, nên không đổi giữa lúc kiểm và lúc đặt.
- **Giữ lượt** trong transaction tạo đơn, sau bước giữ hàng (hủy đơn cũng khóa kho rồi mới tới mã, nên không khóa chéo). Hết lượt thì bỏ cả transaction: không có đơn, giỏ còn nguyên. Đơn hủy → trả lượt đúng một lần.
- **Chia tiền giảm** cho từng dòng theo tỉ lệ, cộng lại đúng từng cent (`money.split`); lưu `discount_cents` trong `items_snapshot` và event `order.order.*`. Trả hàng dùng lại cách chia này.
- **Giới hạn:** mỗi khách dùng một mã một lần; phần trăm tối đa 90, mã trừ tiền phải nhỏ hơn đơn tối thiểu, nên không có đơn 0 đồng. Trợ lý mua hàng chưa dùng mã; hạn mức và giỏ đã duyệt tính trên giá chưa giảm.
- Không có event dùng mã riêng: event đơn hàng đã mang `coupon_id` và số tiền giảm.

### 4.2 Tạo dữ liệu ngẫu nhiên
Thí nghiệm `coupon-random-v1` (tracking-and-experiment): đơn vị `user_id`, 50% nhận mã 10% (treatment), 50% không (control); kết quả theo dõi 14 ngày: có mua, GMV.
- **Trong simulator**, user mô phỏng không tự phản ứng với mã. Vì vậy simulator cần **mô hình phản ứng tổng hợp**: xác suất mua tăng thêm khi có mã phụ thuộc đặc trưng user (độ nhạy giá, tần suất mua) theo một hàm **biết trước**. Nhờ biết hiệu ứng thật, ta đo được độ chính xác uplift trực tiếp — nhưng kết quả chỉ chứng minh pipeline đúng, **không** nói gì về hành vi thật. Ghi rõ điều này.

### 4.3 Mô hình (trong service `forecast`, module `uplift`)
- Thư viện CausalML: có các meta-learner S, T, X, R và Doubly Robust để ước lượng CATE ([CausalML](https://docsearch.algolia.com/mcp/docs/repo/uber/causalml) 📘); sau khi fit, đánh giá trên dữ liệu giữ lại bằng các chỉ số xếp hạng AUUC và Qini ([CausalML validation](https://causalml.readthedocs.io/en/latest/validation.html) 📗).
- So S/T/X-learner (base LightGBM) — không learner nào thắng mọi bài toán (PRODUCT_RESEARCH mục 6); một benchmark lớn trên Criteo Uplift v2.1 (~14 triệu bản ghi) thấy S-learner có Qini cao nhất và top 20% khách theo CATE chiếm 77,7% lượng chuyển đổi tăng thêm ([UpliftBench, 2026](https://arxiv.org/html/2604.06123) 📘) — tham khảo, không kỳ vọng lặp lại trên dữ liệu mô phỏng.
- Chính sách: xếp khách theo uplift dự đoán × GMV kỳ vọng − chi phí mã; chọn top tới hết ngân sách.

### 4.4 Kiểm chứng
1. Offline: Qini/AUUC trên tập giữ lại; với dữ liệu mô phỏng, thêm sai số so với hiệu ứng thật.
2. Online: A/B ba nhánh trong simulator — (a) không phát, (b) phát ngẫu nhiên cùng ngân sách, (c) phát theo uplift. Metric chính: doanh thu ròng (GMV − giảm giá) mỗi user; guardrail: tỉ lệ hủy đơn.

### 4.5 API
`GET|POST /v1/seller/coupons`, `POST /v1/seller/coupons/{id}:end` (scope `seller:promotion:write`), `POST /v1/checkout:preview` (tổng tiền nếu dùng mã, không giữ gì), `coupon_code` trong `POST /v1/checkout`. Còn lại làm cùng chiến dịch: `GET /v1/users/me/coupons`, `POST /v1/seller/campaigns:suggest_targets` (ngân sách → danh sách nhóm + ước tính), `POST /v1/seller/campaigns/{id}:launch` (duyệt).

## 5. ML/AI (lớp 3)
Như 4.3–4.4. Log MLflow: learner, Qini, AUUC, chính sách, kết quả A/B. Đặc trưng user lấy từ Feast (tần suất mua, giá trung bình, độ nhạy giá ước từ lịch sử).

## 6. Vận hành (lớp 4)
- Huấn luyện lại sau mỗi chiến dịch ngẫu nhiên; mô hình cũ không dùng cho chiến dịch có loại mã khác.
- Cảnh báo khi tổng giảm giá trong ngày vượt ngân sách chiến dịch.

## 7. Bảo mật và quyền riêng tư
- Nhắm khách dùng đặc trưng hành vi; người bán **không** thấy danh sách user, chỉ thấy kích thước nhóm và ước tính.
- Mã có `max_redemptions` và gắn user (mã được cấp) để chống chia sẻ; rate limit thử mã.
- Uplift dùng dữ liệu cá nhân cho mục đích marketing → cần đồng ý `marketing` (DATA_PRIVACY mục 2).

## 8. Phương án đã cân nhắc
- Nhắm theo xác suất mua (propensity): loại — có thể phản tác dụng (PRODUCT_RESEARCH mục 6).
- Dùng dữ liệu quan sát (không ngẫu nhiên) để huấn luyện: loại — thiên lệch chọn lọc làm uplift sai.

## 9. Câu hỏi mở
- Hàm phản ứng tổng hợp trong simulator: dạng nào đủ đơn giản để giải thích mà vẫn có hiệu ứng không đồng nhất? Đề xuất: logistic với hiệu ứng tăng theo độ nhạy giá, âm nhẹ với nhóm mua thường xuyên.

## 10. Nguồn
[CausalML](https://docsearch.algolia.com/mcp/docs/repo/uber/causalml) 📘 · [CausalML — Validation](https://causalml.readthedocs.io/en/latest/validation.html) 📗 · [UpliftBench (arXiv 2604.06123)](https://arxiv.org/html/2604.06123) 📘 · [PRODUCT_RESEARCH mục 6](../../PRODUCT_RESEARCH.md) (Amazon Segment Discovery — đã đọc ở đợt research).
