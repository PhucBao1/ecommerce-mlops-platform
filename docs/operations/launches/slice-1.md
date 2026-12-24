# Chốt lát 1: mua hàng cơ bản

> Trạng thái: chờ chủ dự án duyệt · Ngày: 24/12/2026 · Theo [LAUNCH_CHECKLIST](../LAUNCH_CHECKLIST.md) · PRD: [lát 1](../../product/prd/slice-1.md)
> Mọi số đo trên máy dev (12 nhân, 15 GB RAM, cả stack chạy chung, đang dùng swap), 20.000 sản phẩm. Chưa chạy trên EC2.

## Tiêu chí chấp nhận
35/38 AC đạt, 2 đạt một phần, 1 chờ duyệt nhãn.

| Story | AC | Kết quả | Căn cứ |
|---|---|---|---|
| US-1.1 Tìm kiếm | AC1 | **Chờ duyệt nhãn** | NDCG@10 hybrid hơn từ khóa 0,039 ở nửa giữ lại (KTC 95% 0,003–0,077), nhưng nhãn do máy chấm |
| | AC2 | **Một phần** | Top 10 trùng trung bình 96%; 83/87 ý định đạt ngưỡng 80% |
| | AC3 | **Một phần** | 288/300 truy vấn có mã model nằm trong top 3 (96%) |
| | AC4 | Đạt | p99 260 ms (1.000 truy vấn, 8 luồng); 167 ms khi chạy tải hỗn hợp |
| US-1.2 Ràng buộc giá | AC1 | Đạt | `test_understanding.py`, E2E |
| US-1.3 Lọc, gợi ý khi gõ | AC1–AC3 | Đạt | E2E |
| US-1.4 Trang sản phẩm | AC1 | Đạt | `test_public_stock` kiểm mức tồn; phần hiển thị chưa có test tự động |
| | AC2 | Đạt | `test_review.py`, E2E |
| | AC3 | Đạt | p95 186 ms (k6) |
| US-1.5 Gợi ý | AC1, AC2 | Đạt | `test_recommendation.py`, E2E |
| | AC3 | Đạt | Recall@20 hơn thịnh hành 29% (KTC 95% 23–36%) |
| US-1.6 Giỏ khách | AC1 | Đạt | `test_us_1_6_ac1…`, E2E |
| US-1.7 Checkout | AC1–AC4 | Đạt | `test_checkout.py` ca 1, C3; E2E |
| US-1.8 Không bán quá | AC1 | Đạt | k6 trên stack thật: 50 người, 10 cái → 10 đơn `CONFIRMED`, 40 bị từ chối, tồn 0 |
| | AC2 | Đạt | `test_checkout.py` ca 2 |
| US-1.9 Không trừ tiền hai lần | AC1, AC2 | Đạt | `test_checkout.py` ca 4, 5, 7; E2E |
| US-1.10 Thanh toán lỗi | AC1–AC3 | Đạt | `test_checkout.py` ca 3, 8; `test_payments.py`; E2E |
| US-1.11 Đơn hàng | AC1, AC2 | Đạt | `test_carts_orders.py`, E2E |
| US-1.12 Đánh giá | AC1–AC3 | Đạt | `test_review.py`, `test_review_worker.py`, E2E |
| US-1.13 Thí nghiệm | AC1–AC3 | Đạt | `test_experiments.py`; chạy thật ở dưới |
| US-1.14 Dữ liệu hành vi | AC1 | Đạt | Giữ 52,7% event, phủ 12,2% catalog, có phễu trước/sau ([data-foundation 4.3](../../design/data-foundation.md)) |
| | AC2 | Đạt | 5 phiên/phút trong 12 phút: 55 phiên, 6 đơn qua saga, hiện trên dashboard với `simulated=true` |
| | AC3 | Đạt | Offset mọi topic trước và sau backfill giống nhau |
| | AC4 | Đạt | 20.000/20.000 sản phẩm |

## Load test
`make loadtest`, 2 phút, tải đồng thời: 10 tìm kiếm/giây, 10 gợi ý/giây, 2 trang sản phẩm/giây, 2 checkout/giây.

| Hành trình | SLO | Đo được |
|---|---|---|
| Tìm kiếm | 99% < 300 ms | p99 167 ms, 0 lỗi |
| Gợi ý | 99% < 150 ms | p99 123 ms, 0 lỗi |
| Trang sản phẩm | p95 < 1 s | p95 186 ms, 0 lỗi |
| Checkout | ≥ 99,5% thành công, p95 < 1,5 s | 227/227, p95 121 ms |

- Checkout không tính lượt bị từ chối vì hết hàng, đúng định nghĩa trong [SLO](../slo/SLO.md).
- Lần đo đầu **không đạt** (p99 tìm kiếm 593 ms, gợi ý 188 ms), khi simulator, Prometheus và Grafana chạy cùng lúc và máy hết RAM. Tắt chúng rồi đo bốn lần thì cả bốn lần đều đạt. Máy dev không còn dư bộ nhớ để kết luận về tải cao hơn.

## A/B tìm kiếm trên khách mô phỏng
Lần đầu (v1), 8.009 khách, 23.467 lượt tìm. SRM p = 0,048, cao hơn ngưỡng 0,0005 nên dùng được.

| Metric | Từ khóa | Hybrid | Thay đổi (KTC 95%) | Kết luận |
|---|---|---|---|---|
| Tìm thành công | 36,6% | 41,8% | +14,1% (10,0 đến 18,5) | Tốt hơn |
| Click ở top 10 mỗi lượt tìm | 0,310 | 0,363 | +17,2% (12,3 đến 22,3) | Tốt hơn |
| Độ trễ trung bình | 60 ms | 81 ms | +34,4% (31,8 đến 37,0) | **Vượt guardrail +20%** |
| Tỉ lệ có đơn | 0,10% | 0,18% | không đủ mẫu | Chưa kết luận |

- Theo `decision_rule` đã khai báo trước, hybrid **chưa được ship** vì vượt guardrail độ trễ. Độ trễ tuyệt đối vẫn trong SLO 300 ms. Không sửa ngưỡng sau khi đã thấy kết quả.
- **Đã giảm độ trễ** (search 4.3, 6) rồi đo lại bằng thí nghiệm mới, giữ nguyên ngưỡng +20% và mức 8.000 khách:

| Thí nghiệm | Thay đổi trong code | Tìm thành công | Độ trễ từ khóa → hybrid | Guardrail +20% |
|---|---|---|---|---|
| v1 | — | +14,1% (10,0 đến 18,5) | 60 → 81 ms, +34,4% (31,8 đến 37,0) | Vượt |
| v2 | Hai nhánh chạy song song, bớt truy vấn thừa | +14,9% (10,7 đến 19,3) | 44 → 52 ms, +18,6% (15,0 đến 22,2) | Chưa kết luận |
| v3 | Giữ lại vector của câu tìm | +14,9% (10,8 đến 19,3) | 36 → 41 ms, +13,7% (11,2 đến 16,2) | **Đạt** |

- Vẫn **chưa được ship** theo `decision_rule`: v3 mới chạy trong một ngày trên tối thiểu 14, và lần mô phỏng này không có đơn hàng nên guardrail tỉ lệ có đơn chưa đo được. Câu tìm mô phỏng lặp lại nhiều nên việc giữ vector có lợi hơn so với khách thật.
- Số v1 trong hai bảng là lần chạy đầu. Tính lại thì khác vì sau đó có thêm traffic load test; v2, v3 có `stopped_at` hoặc đang chạy riêng nên không lẫn.
- Khách mô phỏng bấm theo quy tắc mình đặt ra (thích hàng cùng danh mục với món cần tìm). Kết quả cho thấy hệ thống đo chạy đúng, không cho biết khách thật thích gì. Mới chạy 1 ngày trên tối thiểu 14.
- Gợi ý trang chủ (`home-diversity-v1`): 98 khách, chưa kết luận được gì.

## Checklist
- [x] Event mới vào Iceberg (`make land-events`), schema và OpenAPI đã commit
- [x] Unit, integration, E2E (14/14) đạt; 9 ca bắt buộc của checkout có test
- [x] Load test đạt SLO ở mức tải trên
- [x] `/health`, `/ready`, `/metrics` cho service mới; dashboard phễu
- [ ] E2E trong CI: cần cả stack, hiện chạy tay bằng `make e2e`
- [ ] Cảnh báo theo SLO cho service của sàn: `rules.yml` mới có luật cho recsys và agent
- [ ] Thử rollback
- [ ] Interleaving (tracking-and-experiment 4.5), đo độ trễ Kafka → Bronze
- [ ] ADR-0017 (tách service gợi ý) còn Proposed
- [ ] Giấy phép Amazon Reviews 2023 trước khi demo công khai
