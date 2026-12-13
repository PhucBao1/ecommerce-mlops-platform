# Design doc: fraud-detection

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 4 · Service: fraud
Liên quan: [PRD lát 4](../product/prd/slice-4.md), [review](review.md), [ops-console](ops-console.md), [checkout-saga](checkout-saga.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục 5](../../PRODUCT_RESEARCH.md), [PRFAQ_ops](../product/PRFAQ_ops.md)

## 1. Bối cảnh và phạm vi
Review được dùng cho sentiment → Feast → điểm gợi ý; review bị thao túng thì gợi ý bị thao túng. Cách ngành làm (PRODUCT_RESEARCH mục 5): Amazon kiểm mọi review trước khi đăng, chắc chắn giả thì chặn, nghi ngờ thì chuyển người điều tra; tín hiệu gồm lịch sử review, quan hệ tài khoản, hành vi rủi ro; dùng GNN để bắt cả nhóm. eBay/BRIGHT và AWS GraphStorm tách embedding theo batch và dự đoán thời gian thực.
Phạm vi lát 4: review giả và đơn bất thường; chưa làm GNN thời gian thực.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** chấm điểm rủi ro mọi review mới trong ≤ 5 s; review rủi ro cao không đi vào sentiment/Feast; hàng đợi cho ops; đo được recall trên review giả chèn có kiểm soát.
- **Không phải:** gian lận thanh toán thẻ (không có thẻ thật); xử phạt tự động tài khoản.

## 3. Sản phẩm (lớp 1)
- Review mới: điểm < ngưỡng thấp → đăng; giữa hai ngưỡng → đăng nhưng **không** dùng cho sentiment/gợi ý và vào hàng đợi; > ngưỡng cao → `PENDING` (ẩn) chờ ops.
- Ops (ops-console) xem lý do (đặc trưng đóng góp nhiều nhất), xử lý: giữ / ẩn / đánh dấu tài khoản.
- Metric: precision@50 của hàng đợi (EVAL_PLAN ≥ 0,5), thời gian xử lý mỗi ca, recall trên bộ chèn.

## 4. Kỹ thuật (lớp 2)
### 4.1 Luồng
`review.review.submitted.v1` → fraud (consumer) → đặc trưng (Redis + truy vấn review_db/order_db qua API nội bộ) → điểm → `fraud.risk.flagged.v1` (nếu ≥ ngưỡng giữa) → review service cập nhật `status`; consumer sentiment **chỉ xử lý review đã có quyết định "an toàn"** (đổi thứ tự: sentiment tiêu thụ `review.review.moderated.v1` thay vì `submitted`).

### 4.2 Đặc trưng (giai đoạn 1: luật + GBDT)
| Nhóm | Ví dụ |
|---|---|
| Tài khoản | tuổi tài khoản, số review 24 h/7 ngày, tỉ lệ 5 sao |
| Giao dịch | có `is_verified_purchase`, thời gian từ giao hàng tới review, giá trị đơn |
| Nội dung | điểm bộ phân loại spam PhoBERT (review tiếng Việt), độ dài, trùng gần (MinHash) với review khác, độ lệch sentiment–rating, có link/SĐT quảng cáo |
| Quan hệ | số tài khoản cùng `anonymous_id`/IP băm, nhiều tài khoản cùng review một sản phẩm trong cửa sổ ngắn |
| Sản phẩm | tốc độ review bất thường so với lịch sử sản phẩm |
Mô hình LightGBM; ngưỡng chọn theo precision mục tiêu của hàng đợi.

### 4.3 Nhãn
Hai nguồn nhãn, cho hai loại tín hiệu:
- **Nội dung tiếng Việt — nhãn thật:** ViSpamReviews (review từ sàn TMĐT VN, nhãn spam nhị phân + đa lớp; baseline PhoBERT macro-F1 86,89% nhị phân, 72,17% đa lớp — [arXiv 2207.14636](https://arxiv.org/abs/2207.14636) 📘). Fine-tune PhoBERT thành **bộ phân loại nội dung** cho review tiếng Việt viết trên sàn; điểm của nó là một đặc trưng của mô hình tổng.
- **Hành vi/quan hệ — nhãn chèn:** không có nhãn thật cho tấn công theo nhóm → **chèn review giả có kiểm soát** (`tools/fraud_injector/`): nhóm tài khoản mới viết 5 sao hàng loạt, review sao chép có sửa nhẹ, review không mua. Mọi con số của phần này là **trên dữ liệu chèn**.
- Review Amazon (tiếng Anh) có `verified_purchase` và `helpful_vote` thật → dùng làm đặc trưng và để kiểm tỉ lệ cờ trên dữ liệu "sạch" (dương tính giả), không có nhãn spam.
- Quyết định của ops trở thành nhãn thật theo thời gian.

### 4.4 Đơn bất thường
Cùng service, mô hình riêng trên `order.*`: nhiều đơn COD giá trị lớn từ tài khoản mới, nhiều tài khoản cùng địa chỉ băm, tỉ lệ hủy cao. Chỉ gắn cờ cho ops, không chặn đơn ở lát 4.

### 4.5 Giai đoạn 2 (sau lát 4)
GNN trên đồ thị user–product–session (batch embedding hằng đêm + chấm điểm thời gian thực theo kiểu BRIGHT) khi GBDT đã có baseline đo được.

## 5. ML/AI (lớp 3)
- Đánh giá: bộ phân loại nội dung — macro-F1 trên tập test của ViSpamReviews, so với baseline của bài báo; mô hình tổng — PR-AUC, precision@k, recall theo từng kiểu gian lận chèn; tách thời gian train/test.
- Theo dõi trôi: tỉ lệ cờ theo ngày; cảnh báo khi tăng đột biến.
- MLflow cho mọi lần train; ngưỡng lưu cùng phiên bản model.

## 6. Vận hành (lớp 4)
- SLO: chấm điểm p95 < 5 s từ lúc có event.
- Fraud lỗi → review vẫn đăng nhưng **không** vào sentiment (fail-safe cho gợi ý), cảnh báo.

## 7. Bảo mật và quyền riêng tư
- IP và `anonymous_id` chỉ lưu dạng băm có salt; xóa theo `identity.user.deleted.v1`.
- Không tiết lộ lý do chi tiết cho người viết review (tránh dạy kẻ gian lách luật).

## 8. Phương án đã cân nhắc
- LLM phân loại review giả: đắt cho mọi review, khó giải thích; có thể dùng sau cho ca khó trong hàng đợi.

## 9. Câu hỏi mở
- Ngưỡng hai mức đặt theo dung lượng xử lý của ops (bao nhiêu ca/ngày).

## 10. Nguồn
[PRODUCT_RESEARCH mục 5](../../PRODUCT_RESEARCH.md) (Amazon, AWS GraphStorm, eBay BRIGHT — đã đọc ở đợt research) · [ViSpamReviews (arXiv 2207.14636)](https://arxiv.org/abs/2207.14636) 📘 · [data-foundation](data-foundation.md).
