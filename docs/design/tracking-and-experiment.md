# Design doc: tracking-and-experiment

Trạng thái: Draft (phần lát 0 đã cài 15/12/2026: 4.1 tối thiểu, thư viện 4.3) · Ngày: 12/12/2026 · Lát cắt: 0 (gán nhóm tối thiểu), 1 (đầy đủ) · Service: tracking-ingest, experiment
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [TRACKING_PLAN](../product/TRACKING_PLAN.md), [PRODUCT_RESEARCH_2 Phần I](../../PRODUCT_RESEARCH_2.md), [ARCHITECTURE_V2 mục 11–12](../architecture/ARCHITECTURE_V2.md), [frontend-foundation](frontend-foundation.md) mục 4.4, [search](search.md), [recsys-v2](recsys-v2.md)

## 1. Bối cảnh và phạm vi
Hiện trạng (đọc code):
- `recsys_api/main.py`: `md5(customer_id) % 100 < 10` → "experiment". Mọi thí nghiệm tương lai dùng chung một cách chia → kết quả các thí nghiệm dính nhau. Biến thể khác nhau ở `diversity_limit` (code 4/5, README ghi 2/3 — tài liệu đã lệch code).
- `gold_ab_test_results.sql`: tính CTR, tỉ lệ mua theo nhóm/ngày; **không kiểm SRM**, không có khoảng tin cậy, dùng "lượt gợi ý" làm mẫu số (không phải user) → sai đơn vị phân tích.
- Không có event hành vi từ giao diện.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** event theo TRACKING_PLAN đi vào Iceberg; gán nhóm độc lập theo thí nghiệm; log exposure; báo cáo có SRM, guardrail, khoảng tin cậy, đúng đơn vị; interleaving cho search/recsys.
- **Không phải:** nền tảng thí nghiệm tự phục vụ có UI tạo thí nghiệm (YAML trong repo là đủ); phương pháp tuần tự/Bayes (sau).

## 3. Sản phẩm (lớp 1)
Người dùng cuối không thấy. Ops (lát 4) xem trang kết quả, trong đó cảnh báo SRM/guardrail hiện **trước** con số chính (DESIGN_SYSTEM `ExperimentResult`).

## 4. Kỹ thuật (lớp 2)

### 4.1 tracking-ingest
- `POST /v1/track` (gọi từ BFF, không công khai trực tiếp): nhận lô ≤ 50 event.
- Kiểm tên event thuộc TRACKING_PLAN và thuộc tính theo schema Avro; event sai → đếm metric + bỏ (không làm hỏng cả lô).
- Gắn: `user_id` (từ JWT người dùng mà BFF đính kèm — không từ body), `session_id`, `experiment_assignments` (gọi experiment, cache theo session), `occurred_at` của client nhưng kẹp vào ±5 phút so với giờ server.
- Gửi Kafka `track.*.v1` bằng `ecom_events.producer`. Spark streaming → `bronze.track_events` → dbt.

**Đã cài ở lát 0 (US-0.9 AC1)** — `services/tracking_ingest`, compose profile `commerce`:
- Body `{session_id, events: [{event, occurred_at, properties}]}` (`extra="forbid"` → `user_id` trong body là 422); 1–50 event, quá → 422. Trả 202 `{accepted, rejected: [{index, code}]}`.
- Khách chưa đăng nhập: không token, `user_id = null`, `actor = {type: user, id: "anonymous"}`. Có token: phải `aud tracking-ingest` (mapper trên client `storefront`, `seller`, `ops`) và là của user — token agent → 403.
- Kiểm: tên thuộc schema `track.*` có trong `ecom_events` (TRACKING_PLAN → schema → code); thuộc tính **ngoài** schema → bỏ event (`UNKNOWN_PROPERTY`) vì fastavro bỏ qua khoá thừa và đó là đường PII lọt vào; sai kiểu → `INVALID_PROPERTIES`.
- Kafka key = `session_id`. Gán nhóm tính tại chỗ bằng `ecom_common.experiments` (chưa có experiment service — lát 1).
- BFF: `frontend/packages/tracking` (`track()` kiểu chặt theo danh mục event, lô 20 event/5 giây, `sendBeacon` khi tab ẩn/đóng, cookie `ecom_sid` trượt 30 phút) → `POST /api/track` của storefront (`withOptionalAuth`: khách vẫn gửi được, có phiên thì đính token) → `tracking-ingest:8000`.
- Chưa làm: `anonymous_id`, `surface`, `simulated` trong event (TRACKING_PLAN) — schema `track.page.viewed.v1` hiện chỉ có `page`, `referrer`; thêm khi có simulator REES46 (lát 1).

### 4.2 Khai báo thí nghiệm (`configs/experiments/*.yaml`)
```yaml
id: search-ranker-hybrid-v1
hypothesis: Hybrid RRF tăng tỉ lệ tìm kiếm thành công so với chỉ từ khóa
unit: user_id            # hoặc session_id cho khách chưa đăng nhập
salt: 7f3a…              # sinh ngẫu nhiên, riêng mỗi thí nghiệm
allocation: {control: 50, treatment: 50}
traffic_pct: 100
surfaces: [storefront.search]
metrics:
  primary: search_success_rate
  secondary: [search_ctr_at_10, zero_result_rate]
  guardrails: {checkout_conversion: -1%, search_p95_ms: +20%}
decision_rule: ship nếu primary tăng có ý nghĩa và không guardrail nào xấu đi quá ngưỡng
start: 2027-01-05
min_duration_days: 14
```

### 4.3 Gán nhóm
- `bucket = int(sha256(salt + ":" + unit_id)[:8], 16) % 10000`; mỗi thí nghiệm có salt riêng → các thí nghiệm trực giao nhau (sửa lỗi md5 dùng chung).
- API: `GET /v1/assignments?unit_id=&surface=` → danh sách `{experiment_id, variant}`; thuần tính toán từ cấu hình, cache trong process → p99 vài ms.
- Thư viện `ecom_common.experiments` tính cục bộ được (không cần gọi mạng) cho service nóng như search/recsys; cấu hình đồng bộ từ experiment service.
- **Đã cài ở lát 0 (US-0.9 AC2):** `ecom_common.experiments` — `assign(exp, unit_id)`, `assignments(exps, units, surface)`, `load_experiments(dir)`. Chọn biến thể bằng một bucket băm riêng (`salt + ":variant"`) để giảm `traffic_pct` không đổi tỉ lệ giữa các biến thể. Nạp cấu hình bỏ file bắt đầu bằng `_` (`_example.yaml`), trùng `id`/`salt` → lỗi; `salt` phải để trong ngoặc kép (YAML đọc salt toàn số thành int — gặp khi làm). Test: cùng user ra cùng biến thể; hai thí nghiệm khác salt qua kiểm chi-bình-phương 2×2 trên 20.000 user. API `GET /v1/assignments` (experiment service) để lát 1.
- **Exposure:** service log `experiment.exposure.logged.v1` **tại thời điểm biến thể thực sự ảnh hưởng tới thứ người dùng thấy** (search trả kết quả theo ranker biến thể), không phải lúc gán nhóm. Phân tích chỉ tính user đã exposure.

### 4.4 Phân tích (job hằng ngày, dbt + Python)
1. **SRM trước tiên:** kiểm chi-bình-phương giữa số unit thực tế và tỉ lệ cấu hình; p < 0,0005 → đánh dấu kết quả không dùng được (ngưỡng và mức độ phổ biến của SRM theo nghiên cứu của Microsoft đã tóm tắt trong PRODUCT_RESEARCH_2).
2. Metric tính **theo unit** (user), không theo lượt hiển thị; metric tỉ lệ dạng tử/mẫu dùng phương pháp delta cho phương sai.
3. Báo cáo: hiệu ứng, khoảng tin cậy 95%, guardrail, số ngày chạy, cảnh báo chạy chưa đủ `min_duration_days`.
4. Thay `gold_ab_test_results.sql` bằng `gold_experiment_results` (theo unit, có SRM).

### 4.5 Interleaving (search, recsys)
Team-draft interleaving: trộn kết quả hai ranker vào một danh sách, ghi ranker nguồn của từng vị trí trong `search.query.served.v1`; click quy cho ranker nguồn. Dùng làm vòng lọc nhanh trước A/B (độ nhạy cao hơn nhiều theo số liệu DoorDash/Netflix trong PRODUCT_RESEARCH_2). Thử trước trên simulator REES46.

### 4.6 Chuyển đổi recsys
Bỏ `_get_experiment_group` trong recsys; thay bằng `ecom_common.experiments.assign("recsys-diversity-v1", user_id)`; giữ hai giá trị `diversity_limit` hiện có làm hai biến thể; sửa README cho khớp code.

## 5. ML/AI (lớp 3)
Thí nghiệm ranker search, recsys, và prompt/model agent (lát 2) dùng chung cơ chế. Ranker phải qua eval offline (EVAL_PLAN) mới được vào thí nghiệm.

## 6. Vận hành (lớp 4)
- Metric: event nhận/bỏ theo tên, độ trễ ingest → Kafka, độ trễ Kafka → Bronze.
- Đổi cấu hình thí nghiệm đang chạy (tỉ lệ, salt) bị chặn bởi CI (chỉ được dừng).
- Data quality: Great Expectations kiểm `session_id` không rỗng, tỉ lệ event có `experiment_assignments`.

## 7. Bảo mật và quyền riêng tư
Event tracking không chứa PII (TRACKING_PLAN); `user_id` là định danh giả; IP không lưu trong event.

## 8. Phương án đã cân nhắc
- Dùng nền tảng có sẵn (GrowthBook, Unleash): đáng cân nhắc; tự làm ở đây vì mục tiêu học và vì phân tích cần nối với Iceberg/dbt. *Chưa research so sánh.*

## 9. Câu hỏi mở
- Đơn vị cho khách chưa đăng nhập là `session_id` → user đăng nhập giữa chừng đổi đơn vị. Đề xuất: thí nghiệm trên storefront dùng `anonymous_id` (cookie dài hạn) và ghép với `user_id` khi đăng nhập.

## 10. Nguồn
[PRODUCT_RESEARCH_2](../../PRODUCT_RESEARCH_2.md) Phần I (Microsoft, Spotify, Airbnb, DoorDash — đã đọc ở đợt research) · Code: `recsys_api/main.py`, `recsys_api/README.md`, `dbt_project/models/marts/gold_ab_test_results.sql`.
