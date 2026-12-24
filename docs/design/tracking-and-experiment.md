# Design doc: tracking-and-experiment

Trạng thái: Implemented 24/12/2026 (chưa làm: interleaving ở 4.5) · Ngày: 12/12/2026 · Lát cắt: 0 (gán nhóm tối thiểu), 1 (đầy đủ) · Service: tracking-ingest, experiment
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [TRACKING_PLAN](../product/TRACKING_PLAN.md), [PRODUCT_RESEARCH_2 Phần I](../../PRODUCT_RESEARCH_2.md), [ARCHITECTURE_V2 mục 11–12](../architecture/ARCHITECTURE_V2.md), [frontend-foundation](frontend-foundation.md) mục 4.4, [search](search.md), [recsys-v2](recsys-v2.md)

## 1. Bối cảnh và phạm vi
Hiện trạng lúc viết (đã thay ở lát 1):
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

**Thêm ở lát 1 (US-1.13, US-1.14):**
- Envelope có `anonymous_id` và `simulated`. `anonymous_id` là cookie `ecom_vid` (httpOnly, 180 ngày, `proxy.ts` gắn trước khi trang render), BFF chuyển vào bằng header `X-Visitor-Id`. Nó tách khỏi cookie giỏ hàng: ID giỏ mở được giỏ nên không được đưa vào event.
- `simulated` không do client khai báo mà suy từ tiền tố `sim-` của `user_id`, `session_id` hoặc `anonymous_id`. Nhờ vậy event đơn hàng do saga phát sau vẫn mang cờ đúng.
- `surface` chưa có trong event `track.*`: mới có một giao diện gửi event.
- Job `land_events` (Spark, `availableNow`) đọc `track|search|recsys|experiment|order` → `bronze.events`; chạy lại không nhân đôi, job sau khử trùng theo `event_id`.

### 4.2 Khai báo thí nghiệm (`configs/experiments/*.yaml`)
```yaml
id: search-ranker-hybrid-v1
hypothesis: Hybrid RRF tăng tỉ lệ tìm kiếm thành công so với chỉ từ khóa
status: running          # hoặc stopped, kèm stopped_at: phân tích bỏ mọi event từ lúc đó
unit: anonymous_id       # hoặc user_id, session_id
salt: 7f3a…              # sinh ngẫu nhiên, riêng mỗi thí nghiệm
allocation: {control: 50, treatment: 50}
traffic_pct: 100
surfaces: [storefront.search]
params: {control: {ranker: keyword-v1}, treatment: {ranker: hybrid-v1}}
metrics:
  primary: search_success_rate
  secondary: [zero_result_rate, search_ctr_at_10]
  guardrails: {order_conversion: -1%, search_latency_ms: +20%}
decision_rule: ship nếu primary tăng có ý nghĩa và không guardrail nào xấu đi quá ngưỡng
start: 2027-01-05
min_duration_days: 14
```

### 4.3 Gán nhóm
- `bucket = int(sha256(salt + ":" + unit_id)[:8], 16) % 10000`; mỗi thí nghiệm có salt riêng → các thí nghiệm trực giao nhau (sửa lỗi md5 dùng chung).
- API: `GET /v1/assignments?unit_id=&surface=` → danh sách `{experiment_id, variant}`; thuần tính toán từ cấu hình, cache trong process → p99 vài ms.
- Thư viện `ecom_common.experiments` tính cục bộ được (không cần gọi mạng) cho service nóng như search/recsys; cấu hình đồng bộ từ experiment service.
- **Đã cài ở lát 0 (US-0.9 AC2):** `ecom_common.experiments` — `assign(exp, unit_id)`, `assignments(exps, units, surface)`, `load_experiments(dir)`. Chọn biến thể bằng một bucket băm riêng (`salt + ":variant"`) để giảm `traffic_pct` không đổi tỉ lệ giữa các biến thể. Nạp cấu hình bỏ file bắt đầu bằng `_` (`_example.yaml`), trùng `id`/`salt` → lỗi; `salt` phải để trong ngoặc kép (YAML đọc salt toàn số thành int — gặp khi làm). Test: cùng user ra cùng biến thể; hai thí nghiệm khác salt qua kiểm chi-bình-phương 2×2 trên 20.000 user. Lát 1 thêm đơn vị `anonymous_id`, `params` theo biến thể, `status` và `choose()`.
- **Service `experiment`** (không có DB): `GET /v1/assignments`, `GET /v1/experiments`, `GET /v1/experiments/{id}/results`. Kết quả đặt `usable` và `warnings` trước mọi con số.
- **Đang chạy:** `search-ranker-hybrid-v3` (từ khóa ↔ hybrid; v1, v2 đã dừng, xem [kết quả](../operations/launches/slice-1.md)), `home-diversity-v1` (4 ↔ 2 sản phẩm mỗi danh mục ở trang chủ). Request không có cookie khách dùng mặc định và không vào thí nghiệm.
- **Exposure:** service log `experiment.exposure.logged.v1` **tại thời điểm biến thể thực sự ảnh hưởng tới thứ người dùng thấy** (search trả kết quả theo ranker biến thể), không phải lúc gán nhóm. Phân tích chỉ tính user đã exposure.

### 4.4 Phân tích (job hằng ngày `experiment_results`, Spark + Python)
1. **SRM trước tiên:** kiểm chi-bình-phương giữa số unit thực tế và tỉ lệ cấu hình; p < 0,0005 → đánh dấu kết quả không dùng được (ngưỡng và mức độ phổ biến của SRM theo nghiên cứu của Microsoft đã tóm tắt trong PRODUCT_RESEARCH_2).
2. Metric tính **theo unit** (user), không theo lượt hiển thị; metric tỉ lệ dạng tử/mẫu dùng phương pháp delta cho phương sai. Khoảng tin cậy của thay đổi tương đối tính theo Fieller, nên luôn khớp với p-value kể cả khi mẫu nhỏ.
3. Báo cáo: hiệu ứng, khoảng tin cậy 95%, guardrail, số ngày chạy, cảnh báo chạy chưa đủ `min_duration_days`.
4. Ghi `gold.experiment_results` và file JSON cho service `experiment` (thay `gold_ab_test_results.sql`, `ab_significance.py` cũ).

| Metric | Tử / mẫu của một đơn vị | Chiều tốt |
|---|---|---|
| `search_success_rate` | lần tìm có click trong 30 giây / lần tìm (trang đầu) | cao |
| `zero_result_rate` | lần tìm không có kết quả / lần tìm | thấp |
| `search_ctr_at_10` | số click ở 10 vị trí đầu / lần tìm | cao |
| `search_latency_ms` | tổng độ trễ / lần tìm | thấp |
| `reco_ctr` | khối gợi ý trang chủ có click / khối đã hiện | cao |
| `order_conversion` | 1 nếu có đơn được xác nhận / 1 | cao |
| `gmv_per_unit` | tổng tiền đơn (USD) / 1 | cao |

- Chỉ tính hành vi từ lần exposure đầu tiên; đơn vị thấy hơn một biến thể bị loại và được đếm trong cảnh báo.
- Guardrail chỉ "đạt" khi cả khoảng tin cậy nằm trong ngưỡng. Mẫu nhỏ thì ghi "chưa kết luận".
- Độ trễ dùng trung bình, không dùng p95: p95 theo đơn vị cần bootstrap, chưa làm.
- Kiểm bằng mô phỏng (`test_experiments.py`): khi hai nhóm giống nhau, khoảng tin cậy phủ 0 ở 93–97% số lần; tính theo lượt thay vì theo đơn vị thì báo động giả hơn 15%.

### 4.5 Interleaving (search, recsys) — chưa làm
Team-draft interleaving: trộn kết quả hai ranker vào một danh sách, ghi ranker nguồn của từng vị trí trong `search.query.served.v1`; click quy cho ranker nguồn. Dùng làm vòng lọc nhanh trước A/B (độ nhạy cao hơn nhiều theo số liệu DoorDash/Netflix trong PRODUCT_RESEARCH_2). Thử trước trên simulator REES46.

### 4.6 Chuyển đổi recsys
Bỏ `_get_experiment_group` trong recsys; thay bằng `ecom_common.experiments.assign("recsys-diversity-v1", user_id)`; giữ hai giá trị `diversity_limit` hiện có làm hai biến thể; sửa README cho khớp code. **Đã làm** (`configs/experiments/recsys-diversity-v1.yaml`, 90/10). recsys cũ chưa phát event theo envelope nên không có exposure và không nằm trong báo cáo.

## 5. ML/AI (lớp 3)
Thí nghiệm ranker search, recsys, và prompt/model agent (lát 2) dùng chung cơ chế. Ranker phải qua eval offline (EVAL_PLAN) mới được vào thí nghiệm.

## 6. Vận hành (lớp 4)
- Metric: `tracking_events_total{event, outcome, simulated}`. Độ trễ ingest → Kafka và Kafka → Bronze: chưa đo.
- Đổi cấu hình thí nghiệm đang chạy (tỉ lệ, salt) bị chặn bởi CI: `tools/check_experiments.py` (chỉ được dừng).
- Data quality: Great Expectations kiểm `session_id` không rỗng, tỉ lệ event có `experiment_assignments`.

## 7. Bảo mật và quyền riêng tư
Event tracking không chứa PII (TRACKING_PLAN); `user_id` là định danh giả; IP không lưu trong event.

## 8. Phương án đã cân nhắc
- Dùng nền tảng có sẵn (GrowthBook, Unleash): đáng cân nhắc; tự làm ở đây vì mục tiêu học và vì phân tích cần nối với Iceberg/dbt. *Chưa research so sánh.*

- CUPED và kiểm định tuần tự: để khi có người dùng thật. CUPED cần dữ liệu trước thí nghiệm, khách ẩn danh mới thì không có ([PRODUCT_RESEARCH_4](../../PRODUCT_RESEARCH_4.md) mục 6).

## 9. Câu hỏi mở
- ~~Đơn vị cho khách chưa đăng nhập~~ — **Đã chọn** `anonymous_id`: không đổi khi khách đăng nhập giữa chừng. Đơn hàng quy về trình duyệt người mua dùng gần nhất. Hạn chế: một người dùng hai trình duyệt là hai đơn vị.

## 10. Nguồn
[PRODUCT_RESEARCH_2](../../PRODUCT_RESEARCH_2.md) Phần I (Microsoft, Spotify, Airbnb, DoorDash — đã đọc ở đợt research) · Code: `recsys_api/main.py`, `recsys_api/README.md`, `dbt_project/models/marts/gold_ab_test_results.sql`.

Bài gốc: phương pháp delta — [Deng và cộng sự, KDD 2018](https://arxiv.org/abs/1803.06336) 📘 · Fieller — [Fieller, 1954](https://www.jstor.org/stable/2984043) 📙 · SRM — [Fabijan và cộng sự, KDD 2019](https://doi.org/10.1145/3292500.3330722) 📘, ngưỡng 0,0005 theo [bài viết của Microsoft](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/) 📗 · interleaving — [Chapelle và cộng sự, 2012](https://www.microsoft.com/en-us/research/?p=162219) 📙.

Deng và cộng sự khuyên dùng khoảng delta có sửa lệch vì đơn giản, và cho rằng lợi thế của Fieller chỉ đáng kể khi mẫu nhỏ. Dự án chọn Fieller vì thí nghiệm ở đây có thể ít mẫu.
