# Design doc: recsys-v2

Trạng thái: Implemented (gợi ý 3 vị trí, A/B độ đa dạng), Draft (mô hình phiên, LTR) · Ngày: 12/12/2026, sửa 24/12/2026 · Lát cắt: 1 · Service: recommendation
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [data-foundation](data-foundation.md), [catalog](catalog.md), [tracking-and-experiment](tracking-and-experiment.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [identity-and-auth](identity-and-auth.md), [ADR-0017](../architecture/adr/0017-recommendation-service.md)

## 1. Bối cảnh và phạm vi
Hiện trạng (`recsys_api/main.py`, `loaders.py`, README):
- `POST /recommend {customer_id, top_k}`: cache Redis → A/B md5 → Feast (sentiment gần nhất) → Two-Tower → FAISS/Qdrant 200 ứng viên → chỉnh điểm theo sentiment → lọc đã mua → rerank (giá, sentiment, chất lượng) → top-k kèm lý do. `POST /recommend/session`: SASRec theo chuỗi phiên.
- Dữ liệu item từ `item_lookup.parquet`, lịch sử từ `user_history.parquet` (người viết review Tiki, dữ liệu cũ sẽ bỏ — ADR-0012) — thưa.
- Có thêm LightGCN, XGBoost LTR, ensemble. Serving **chỉ dùng blend trọng số cố định** (`reranker.py`, 7 tín hiệu); LTR LambdaMART đã train nhưng bị thay vì dựa gần như hoàn toàn vào `category_match` (README mục IV). `rerank_candidates()` vẫn gọi `_get_ltr_model()` nhưng không dùng kết quả — code thừa, gỡ khi làm lát này.
Phạm vi lát 1: đổi dữ liệu nguồn, danh tính, vị trí hiển thị, event. **Khác bản nháp:** không giữ được mô hình cũ vì artifact train trên dữ liệu Tiki không còn, nên lát 1 có mô hình mới (mục 5) và service mới `services/recommendation`. `services/recsys` không sửa thêm, gỡ cuối lát 2.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** train trên **tương tác thật của Amazon Reviews 2023**; item lấy từ catalog; user lấy từ token; 3 vị trí gợi ý; event `recsys.recommendation.served.v1` có `recommendation_id`. A/B qua experiment service là việc của chặng sau.
- **Không phải:** gợi ý thời gian thực theo từng click trong phiên (SASRec), rerank bằng LTR.

## 3. Sản phẩm (lớp 1)
| Vị trí (`slot`) | Cách tính | Đầu vào | Lý do hiện ra |
|---|---|---|---|
| `home.for_you` | Two-tower theo lịch sử; người mới hoặc tắt cá nhân hóa → thịnh hành | Lịch sử của user và của phiên | "Vì bạn quan tâm …" chỉ khi cùng nhánh danh mục với một sản phẩm trong lịch sử, còn lại "Có thể bạn thích" |
| `pdp.similar` | Láng giềng gần theo vector tiêu đề và vector item, cùng nhánh danh mục | `product_id` | "Tương tự sản phẩm đang xem" |
| `cart.complements` | Cùng người mua, khác danh mục lá, cộng điểm qua các món trong giỏ | Sản phẩm trong giỏ | "Hay được mua cùng …" |

Trang chủ lấy tối đa 4 sản phẩm một danh mục lá. Metric: CTR theo slot, GMV/user (A/B), coverage.

## 4. Kỹ thuật (lớp 2)
### 4.1 API mới
`POST /v1/recommendations` body `{slot, product_id?, cart_product_ids?, personalize, top_k}`. User lấy từ token; khách chưa đăng nhập theo `X-Session-Id` do BFF chuyển vào. `user_id`/`customer_id` trong body bị từ chối. Trả `recommendation_id`, `strategy`, `model_version`, danh sách `{product_id, score, reason}`. Chỉ BFF storefront gọi, không mở ra ngoài. Giữ `/recommend` cũ (service `recsys`) tới hết lát 2 cho Streamlit/agent cũ.

### 4.2 Dữ liệu phục vụ (`recsys_db`)
| Bảng | Từ event | Dùng để |
|---|---|---|
| `items` | `catalog.product.upserted.v1` | Tiêu đề trong lý do, chỉ gợi ý sản phẩm `ACTIVE`; vector của hàng thêm sau lúc train (5.4) |
| `purchases` | `order.order.confirmed.v1`, `.cancelled.v1` (nhóm consumer riêng `recommendation-purchases`) | Đếm người mua cho hàng thịnh hành |
| `stock` | `inventory.stock.adjusted.v1`, `.reserved.v1`, `.released.v1` | Bỏ hàng hết |
| `activity` | `track.product.viewed.v1`, `track.cart_item.added.v1`, `order.order.confirmed.v1`, `.cancelled.v1`, `review.review.submitted.v1` | Lịch sử của user hoặc phiên; sản phẩm đã xem, đã mua không gợi ý lại; chấm 1–2 sao thì bỏ khỏi gu |

`activity` và `purchases` tự xóa sau 90 ngày. Event tới muộn không ghi đè bản mới (so `version`/`stock_version`).

### 4.3 Dữ liệu train
- `make interactions` (Spark): 25.203.043 tương tác của 20.000 sản phẩm đang bán, từ 25,5 triệu dòng thô, ghi Parquet ở `data/dev/gold`. Đăng ký vào Iceberg làm cùng REES46.
- **Mẫu này chỉ gồm tương tác với 20.000 sản phẩm**, chưa phải toàn bộ 3 danh mục (ADR-0016).
- `bought_together` của Amazon **rỗng 100%** trong mẫu, nên mua kèm lấy từ cùng người mua (ít nhất 5 người chung).
- Train và chấm: `make train-recommendation`. Xuất `model.npz`, `items.json`, `metadata.json` vào `data/models/recommendation` và ghi run vào MLflow cục bộ. Thư mục này không commit.

### 4.4 A/B
Bỏ md5; gán qua `ecom_common.experiments` (tracking-and-experiment 4.6). Exposure log khi khối gợi ý thực sự được hiển thị (event `track.recommendation.impressed.v1` từ client mang `recommendation_id`).

### 4.5 Event
`recsys.recommendation.served.v1`: `recommendation_id, slot, strategy, model_version, product_ids[]`; user và phiên ở phong bì. `experiment_assignments` thêm khi có experiment service. Gửi thẳng Kafka, không qua outbox: đây là log phục vụ, mất thì có log cảnh báo chứ không làm hỏng câu trả lời. Client gửi `track.recommendation.impressed.v1` khi khối vào khung nhìn và `track.recommendation.clicked.v1` khi bấm. Thay topic `recsys_predictions` (events-and-outbox 4.5).

## 5. ML/AI (lớp 3)
### 5.1 Mô hình
- **Tháp user từ lịch sử**, không có embedding riêng cho từng user: 20 sản phẩm gần nhất → trung bình có trọng số theo độ mới → MLP. Lý do: phần lớn người trong dữ liệu chỉ có một hai tương tác, và khách của sàn không có trong Amazon. Có một lượt xem là đã cá nhân hóa được.
- **Tháp item:** embedding ID + vector tiêu đề (e5-small, dùng chung với search) + danh mục.
- **Độ phổ biến gần đây đưa vào như một số cho trước.** Bản đầu để model tự học độ phổ biến thì thua baseline thịnh hành (Recall@20 0,023 so với 0,034), vì nó học độ phổ biến của nhiều năm cộng lại.
- Suy luận bằng NumPy trên 20.000 sản phẩm, không cần PyTorch hay chỉ mục vector. Test kiểm điểm NumPy khớp PyTorch.

### 5.2 Kết quả offline
Chia theo thời gian: validation 07–12/2022, test 01–09/2023. Cấu hình chọn trên validation; test chấm một lần với cấu hình đó.

Test, 30.000 người:

| | Recall@20 | NDCG@20 | Coverage@20 |
|---|---|---|---|
| Thịnh hành 30 ngày | 0,0354 | 0,0140 | 0,1% |
| Thịnh hành 90 ngày (tốt nhất) | 0,0359 | 0,0148 | 0,1% |
| Thịnh hành 365 ngày | 0,0332 | 0,0144 | 0,1% |
| Item-kNN (cùng người mua) | 0,0122 | 0,0059 | 93,7% |
| **Two-tower** | **0,0464** | **0,0200** | 13,8% |

Two-tower hơn thịnh hành 90 ngày **29%** về Recall@20, khoảng tin cậy 95% (bootstrap theo người): 23% đến 36%. Trên validation là 21,5% (14,8% đến 28,5%). Bản đang dùng: `history-two-tower-202612240643`, train khoảng 21 phút trên CPU 12 nhân.

- Ngưỡng ra A/B: Recall@20 cao hơn ≥ 2% so với mọi baseline (US-1.5 AC3). Chưa có mô hình cũ để so.
- Con số tuyệt đối thấp vì mỗi người thường chỉ có một sản phẩm phải đoán trong 20.000. Không so trực tiếp được với nghiên cứu khác vì cách lọc dữ liệu khác nhau.
- Mô hình phục vụ là bản train tới 31/12/2022, chưa train lại trên toàn bộ dữ liệu.

### 5.3 Việc sau
- **LTR vs blend:** sau khi train lại trên Amazon, train lại LTR (LambdaMART) với đặc trưng giống blend, nhãn từ tương tác chia theo thời gian. So offline (NDCG@20, độ quan trọng đặc trưng — loại nếu một đặc trưng chiếm áp đảo như lần trước); đạt ngưỡng trên thì A/B `ranker = blend | ltr` qua experiment service, kiểm SRM. Không đạt: giữ blend, ghi kết quả vào MLflow và README.

- **Dành 1–2 chỗ cho hàng mới ở trang chủ (chưa làm):** xếp chung theo điểm thì hàng mới gần như không lên nổi 20 món đầu (5.4). Cần điều kiện dừng và đo bằng A/B vì Recall chung giảm khoảng 4% ([PRODUCT_RESEARCH_4](../../PRODUCT_RESEARCH_4.md) mục 5.4).

### 5.4 Hàng mới và hàng thịnh hành
**Hàng thêm sau lúc train** được gợi ý mà không phải train lại:
1. Consumer lưu tiêu đề, danh mục, ba tính năng đầu khi có `catalog.product.upserted.v1`.
2. Job `embed-new-items` (worker, mỗi 10 giây) tính vector e5 cho món không có trong mô hình. Tách khỏi consumer để model lỗi không đẩy event vào DLQ. Nội dung đổi thì tính lại; chỉ đổi giá thì giữ.
3. API đọc lại mỗi 30 giây (sau khi đã trả lời request, nên không ai phải chờ): vector gợi ý và độ phổ biến = trung bình 20 món giống nhất.

Mô hình xuất trước ngày 24/12/2026 thiếu vector nội dung, service từ chối nạp và `/ready` báo lỗi: chạy lại `make train-recommendation`.

Lần train sau, món đó có trong mô hình thì vector mượn tự hết tác dụng.

| Khối | Hàng mới |
|---|---|
| Tương tự | Có khối trên trang của nó, và nó vào khối của món cùng nhánh danh mục |
| Trang chủ | Xếp chung theo điểm, nên hiếm khi lên; xem nó thì gợi ý đổi theo nó |
| Mua kèm | Không có, vì chưa ai mua chung |

Vector trung bình nằm gần tâm nên trông gần với mọi món. Kiểm bằng cách giấu 2.000 trên 20.000 món của mô hình thật rồi đưa lại như hàng mới: chúng chiếm 27% khối "tương tự" dù chỉ là 10% catalog. Nhân lại độ dài vector trước khi chuẩn hóa thì còn 5%, và khối trên trang của chúng trùng với mô hình đầy đủ 68% (trước đó 61%).

**Hàng thịnh hành** = số **người** mua trên sàn trong 30 ngày + 2.000 người mua giả định chia theo tỉ lệ của Amazon. Món đứng đầu của Amazon được cộng khoảng 7 người, nên sàn còn ít đơn thì gần như theo Amazon, đơn nhiều dần thì số thật lấn át. Số 2.000 là chọn tay, chưa đo. Đếm người chứ không đếm số lượng; đơn hủy không tính. Đơn của khách mô phỏng có tính.

## 6. Vận hành (lớp 4)
- SLO < 150 ms (SLO.md). Đo trong container, 1.500 request, 4 luồng, cả stack chạy trên cùng máy: p99 của trang chủ 136 ms, sản phẩm tương tự 110 ms, mua kèm 119 ms. Đo lại hai khối sau khi thêm hàng mới (5.4), máy ít việc hơn: trang chủ 90–100 ms, tương tự 60–70 ms, ngang bản trước đó. BLAS đặt một luồng; để tự chia luồng thì khối tương tự chậm gấp đôi. **Khác bản nháp:** không cache, vì đã nhanh và cache làm chậm việc bỏ hàng hết hoặc vừa mua.
- `/ready` kiểm DB và artifact. Service gợi ý hỏng thì trang vẫn mở, chỉ thiếu khối gợi ý.
- Metric: `recommendations_served_total{slot,strategy}`, `recommendations_empty_total{slot}`, `recommendation_new_items` (số hàng thêm sau lúc train đang được gợi ý).

## 7. Bảo mật và quyền riêng tư
- User tắt cá nhân hóa (DATA_PRIVACY mục 2) → slot `home.for_you` trả hàng thịnh hành. Lựa chọn nằm ở identity, BFF đọc rồi gửi `personalize`; không đọc được thì coi như đã tắt.
- Không còn nhận `customer_id` từ client.

## 8. Phương án đã cân nhắc
- Sửa tiếp `services/recsys`: loại, xem [ADR-0017](../architecture/adr/0017-recommendation-service.md).
- Embedding cho từng user: loại, xem 5.1.
- Cộng điểm item-kNN vào two-tower: thử năm trọng số trên validation (10.000 người), Recall@20 từ 0,0372 lên nhiều nhất 0,0381, không đáng một bảng và một tham số nữa.

- EASE, và attention thay cho trung bình có trọng số: thử trên validation (30.000 người), Recall@20 lần lượt −7,4% (KTC 95% −12,2% đến −2,7%) và +1,4% (−2,1% đến +5,0%) so với two-tower. Không thay. Chi tiết: [PRODUCT_RESEARCH_4](../../PRODUCT_RESEARCH_4.md) mục 5.2.
- Bỏ ID ngẫu nhiên lúc train để chịu được hàng mới (DropoutNet): không hơn, xem mục 5.4 cùng tài liệu.

## 9. Câu hỏi mở
- 40,2% sản phẩm có ≥ 3 gợi ý mua kèm (ít nhất 5 người chung). Giỏ chỉ có sản phẩm ngoài nhóm này thì không hiện khối. Muốn phủ rộng hơn cần dữ liệu mua chung của sàn, hoặc luật theo danh mục.

## 10. Nguồn
Code: `recsys_api/main.py`, `loaders.py`, `README.md`, `inference_faiss.py`, `reranker.py`.

Bài gốc: hai bước — [Covington và cộng sự, RecSys 2016](https://research.google/pubs/pub45530) 📙 · two-tower — [Yi và cộng sự, RecSys 2019](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/) 📙 · baseline theo thời gian — [Ji và cộng sự, SIGIR 2020](https://arxiv.org/abs/2005.13829) 📘 · mua kèm — [Linden và cộng sự, 2003](https://ieeexplore.ieee.org/document/1167344) 📙.

Yi và cộng sự sửa lệch do lấy mẫu âm trong batch. Ở đây train với softmax trên cả 20.000 sản phẩm nên không cần; khi catalog lớn tới mức phải lấy mẫu âm thì phải thêm. So sánh cách dùng: [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 9.
