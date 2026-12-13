# Design doc: recsys-v2

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 1 · Service: recsys
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [data-foundation](data-foundation.md), [catalog](catalog.md), [tracking-and-experiment](tracking-and-experiment.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [identity-and-auth](identity-and-auth.md)

## 1. Bối cảnh và phạm vi
Hiện trạng (`recsys_api/main.py`, `loaders.py`, README):
- `POST /recommend {customer_id, top_k}`: cache Redis → A/B md5 → Feast (sentiment gần nhất) → Two-Tower → FAISS/Qdrant 200 ứng viên → chỉnh điểm theo sentiment → lọc đã mua → rerank (giá, sentiment, chất lượng) → top-k kèm lý do. `POST /recommend/session`: SASRec theo chuỗi phiên.
- Dữ liệu item từ `item_lookup.parquet`, lịch sử từ `user_history.parquet` (người viết review Tiki, dữ liệu cũ sẽ bỏ — ADR-0012) — thưa.
- Có thêm LightGCN, XGBoost LTR, ensemble. Serving **chỉ dùng blend trọng số cố định** (`reranker.py`, 7 tín hiệu); LTR LambdaMART đã train nhưng bị thay vì dựa gần như hoàn toàn vào `category_match` (README mục IV). `rerank_candidates()` vẫn gọi `_get_ltr_model()` nhưng không dùng kết quả — code thừa, gỡ khi làm lát này.
Phạm vi lát 1: **giữ mô hình**, đổi dữ liệu nguồn, danh tính, vị trí hiển thị, A/B, event. Mô hình nền tảng (foundation model) để lát 5.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** train lại trên **tương tác thật của Amazon Reviews 2023** (3 danh mục, data-foundation tầng 1); item lấy từ catalog; user lấy từ token; 3 vị trí gợi ý; A/B qua experiment service; event `recsys.recommendation.served.v1` có `recommendation_id`.
- **Không phải:** đổi kiến trúc mô hình; gợi ý thời gian thực theo từng click (SASRec phiên đã có, giữ).

## 3. Sản phẩm (lớp 1)
| Vị trí (`slot`) | Mô hình | Đầu vào |
|---|---|---|
| `home.for_you` | Two-Tower + rerank (hiện có); user mới → trending | `user_id` |
| `pdp.similar` | Láng giềng gần theo embedding item | `product_id` |
| `cart.complements` | Đồng mua (item-item từ `fct_user_item_interactions`) | sản phẩm trong giỏ |
Mỗi khối có dòng lý do ngắn (đã có `_build_explanation`). Metric: CTR theo slot, GMV/user (A/B), coverage.

## 4. Kỹ thuật (lớp 2)
### 4.1 API mới
`POST /v1/recommendations` body `{slot, product_id?, cart_variant_ids?, top_k}`; `user_id` lấy từ token (hoặc `anonymous_id` từ BFF). Trả `recommendation_id`, `model_version`, danh sách `{product_id, score, reason}`. Giữ `/recommend` cũ tới hết lát 2 cho Streamlit/agent cũ.

### 4.2 Dữ liệu item
- Consumer `catalog.product.upserted.v1` → bảng item trong Redis/parquet cục bộ của recsys (tiêu đề, giá, danh mục, còn hàng). Bỏ đọc `item_lookup.parquet` lúc khởi động khi bảng item đã đồng bộ.
- Lọc hết hàng trước khi trả (event tồn kho).

### 4.3 Train lại
- Dữ liệu chính: review Amazon (rating + `verified_purchase` + thời gian) trên 3 danh mục làm tương tác user–sản phẩm; huấn luyện embedding trên toàn bộ 3 danh mục, **truy xuất ứng viên giới hạn trong tập con 20.000** đang bán.
- `bought_together` của Amazon → nguồn cho slot `cart.complements` (thay cho đồng mua suy từ REES46).
- REES46 (ánh xạ) + event sống → mô hình phiên SASRec (`/recommend/session`) và đặc trưng phiên.
- Bắt đầu với tương tác của tập con; mở rộng ra cả 3 danh mục khi pipeline Spark ổn (khoảng 132 triệu rating theo số liệu dataset).
- Chia train/val theo thời gian (không ngẫu nhiên). Ghi run vào MLflow với phiên bản dữ liệu (DVC).
- Đặc trưng Feast hiện có giữ nguyên; thêm đặc trưng phiên từ `track.*`.

### 4.4 A/B
Bỏ md5; gán qua `ecom_common.experiments` (tracking-and-experiment 4.6). Exposure log khi khối gợi ý thực sự được hiển thị (event `track.recommendation.impressed.v1` từ client mang `recommendation_id`).

### 4.5 Event
`recsys.recommendation.served.v1`: `recommendation_id, slot, user_id, model_version, product_ids[], experiment_assignments`. Thay topic `recsys_predictions` (events-and-outbox 4.5).

## 5. ML/AI (lớp 3)
- Offline: Recall@20, NDCG@20, coverage, độ mới (EVAL_PLAN); so sánh với baseline "trending".
- Mô hình cá nhân hóa không còn phụ thuộc ánh xạ nhiều-một (chỉ mô hình phiên còn dùng REES46 ánh xạ). Có thể so với các nghiên cứu dùng Amazon Reviews 2023 trên cùng danh mục (chú ý khác cách lọc).
- Ngưỡng ra A/B: +2% Recall@20 so với mô hình đang chạy.
- **LTR vs blend:** sau khi train lại trên Amazon, train lại LTR (LambdaMART) với đặc trưng giống blend, nhãn từ tương tác chia theo thời gian. So offline (NDCG@20, độ quan trọng đặc trưng — loại nếu một đặc trưng chiếm áp đảo như lần trước); đạt ngưỡng trên thì A/B `ranker = blend | ltr` qua experiment service, kiểm SRM. Không đạt: giữ blend, ghi kết quả vào MLflow và README.

## 6. Vận hành (lớp 4)
- SLO < 150 ms (SLO.md); cache theo `(user, slot)` 5 phút, xóa khi user mua.
- `/ready` đã kiểm artifact và Redis/Feast — giữ (k8s probe hiện có dựa vào nó).

## 7. Bảo mật và quyền riêng tư
- User tắt cá nhân hóa (DATA_PRIVACY mục 2) → slot `home.for_you` trả trending.
- Không còn nhận `customer_id` từ client.

## 8. Phương án đã cân nhắc
- Viết lại recsys từ đầu: loại — mô hình hiện có đủ tốt cho lát 1; giá trị nằm ở dữ liệu và đo lường.

## 9. Câu hỏi mở
- `bought_together` có thể thưa hoặc trỏ ra ngoài tập con 20.000 → tỉ lệ sản phẩm có ≥ 3 gợi ý mua kèm trong tập con cần đo; thiếu thì bổ sung bằng đồng xuất hiện trong review cùng user.

## 10. Nguồn
Code: `recsys_api/main.py`, `loaders.py`, `README.md`, `inference_faiss.py`, `reranker.py`.
