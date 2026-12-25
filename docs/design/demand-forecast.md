# Design doc: demand-forecast

Trạng thái: Draft (dữ liệu, mô hình và backtest đã làm; service `forecast` và giao diện chưa) · Ngày: 25/12/2026 · Lát cắt: 3 · Service: forecast
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [data-foundation](data-foundation.md), [seller-center](seller-center.md), [promotion-uplift](promotion-uplift.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục 6](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Người bán cần biết sắp bán bao nhiêu để nhập hàng (P3). Dữ liệu: lượt mua hằng ngày theo sản phẩm từ REES46 đã ánh xạ (backfill) + đơn thật (simulator), cùng giá và lịch khuyến mãi.
PRODUCT_RESEARCH mục 6 chọn hướng: baseline seasonal naive → LightGBM có đặc trưng lịch → Chronos-2 zero-shot có covariate. Kiểm lại model card (12/2026): Chronos-2 giấy phép Apache-2.0, chạy được cả CPU và GPU; covariate quá khứ đặt trong `context_df`, covariate biết trước tương lai đặt trong `future_df` truyền vào `Chronos2Pipeline.predict_df`; context tối đa 8.192, độ dài dự báo tối đa 1.024; đầu ra theo `quantile_levels` ([model card](https://huggingface.co/amazon/chronos-2) 📗). Trang ghi số tham số không nhất quán (0,1B ở tiêu đề, 120M ở mô tả). Chronos-3 ra ngày 06/12/2026 và được trang này khuyên dùng thay; dự án chưa đánh giá.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** dự báo 14 ngày theo sản phẩm có khoảng (p10/p50/p90); tốt hơn seasonal naive trên backtest; đề xuất nhập hàng; chạy được bằng CPU.
- **Không phải:** tối ưu tồn kho đa kho, lead time thật của nhà cung cấp (dùng tham số người bán nhập).

## 3. Sản phẩm (lớp 1)
Trang Tồn kho (seller-center): biểu đồ bán 60 ngày + dự báo 14 ngày có dải p10–p90; cảnh báo "có thể hết hàng trong N ngày"; đề xuất nhập = nhu cầu p90 trong (lead time + chu kỳ nhập) − tồn khả dụng. Nói rõ là **dự báo trên dữ liệu mô phỏng**.
Metric: tỉ lệ ngày hết hàng, tỉ lệ đề xuất nhập được chấp nhận.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu
**Đã làm** (`ml/forecast`, `python -m demand_forecast.data`): bảng `fct_daily_product_demand(product_id, date, units, source)` từ số review/ngày của Amazon (`source=amazon_review_proxy`), 01/01/2019–28/02/2023, 19.919 sản phẩm, 17,5 triệu lượt. Chỉ ghi ngày có bán; ngày vắng nghĩa là 0. Bảng `products` đi kèm giữ ngày có review đầu tiên và nhóm.
- **Dừng ở 28/02/2023:** từ tháng 4/2023 tập dữ liệu bị cắt dần (tháng 8/2023 còn chưa tới 10% mức đầu năm), không phải nhu cầu giảm.
- **Hai nhóm**, tính lại ở mỗi điểm cắt và chỉ từ dữ liệu trước đó: *bán đều* = trung bình ≥ 1/ngày trong 364 ngày trước (hàng mới: từ ngày đầu tiên), còn lại là *bán thưa*. Khoảng 2.350–2.600 sản phẩm bán đều, chiếm 57% lượng bán của 8 kỳ báo cáo.
- **Chưa làm:** nguồn REES46 và đơn thật, `avg_price_cents`, `promo_flag`, `in_stock_flag`. Amazon không có giá, khuyến mãi hay tồn kho theo ngày, nên không có gì để điền. Khi thêm đơn thật, ngày hết hàng phải đánh dấu `in_stock_flag=0` và loại khỏi sai số (bán 0 vì không có hàng ≠ không có nhu cầu).

### 4.2 Mô hình
| Mô hình | Cách làm | Vai trò |
|---|---|---|
| Seasonal naive (chu kỳ 7) | p50 = cùng thứ tuần trước; khoảng theo độ lệch của sai số mùa vụ 364 ngày | Baseline bắt buộc |
| Croston (sửa lệch SBA), TSB | Hệ số làm trơn 0,1; phân vị bằng nhị thức âm theo độ phân tán của từng sản phẩm | Baseline hàng bán thưa |
| LightGBM quantile | Một model cho cả catalog, mỗi phân vị một model | Ứng viên |
| **LightGBM Tweedie** | Một model cho trung bình; phân vị bằng nhị thức âm như trên | **Được chọn cho cả hai nhóm** |
| Chronos-2 zero-shot | 256 ngày gần nhất, không covariate, CPU | Ứng viên |

Đặc trưng LightGBM: trung bình 7–364 ngày, tỉ lệ ngày có bán, số ngày từ lần bán cuối, cùng thứ trong 1/4/8 tuần, cùng kỳ năm trước của sản phẩm và của cả catalog, thứ trong tuần. Không có ngày lễ Việt Nam (người mua ở Mỹ), giá, khuyến mãi (không có dữ liệu).

**Backtest rolling-origin:** 8 điểm cắt cách nhau 28 ngày (03/08/2022–15/02/2023), mỗi điểm 14 ngày, sản phẩm có ≥ 30 ngày lịch sử. LightGBM train lại ở mỗi điểm cắt, đích học kết thúc trước điểm cắt. Tham số LightGBM đặt trước, không dò; 3 điểm cắt cũ hơn (05–07/2022) chỉ dùng để chạy thử và chọn độ dài ngữ cảnh của Chronos-2. Kết quả ở mục 5.

### 4.3 Phục vụ
- **Đã làm:** `make forecast` (`python -m demand_forecast.predict`) ghi parquet cùng cột với bảng dưới. `run_date` là ngày đầu tiên của 14 ngày. Sản phẩm dưới 30 ngày lịch sử không có dòng nào.
- **Dời ngày:** dữ liệu dừng ở 28/02/2023, nên lấy bội nhỏ nhất của 364 ngày đưa `run_date` về trong khoảng có dữ liệu (giữ thứ trong tuần). Hiện là 1.456 ngày: chạy 25/12/2026 dùng lịch sử tới hết 29/12/2022. Từ 25/02/2027 tự chuyển sang 1.820 ngày.
- **Chưa làm:** job hằng ngày (Airflow) dự báo mọi sản phẩm còn bán → bảng `forecasts(product_id, run_date, horizon_date, p10, p50, p90, model_version)` trong `forecast_db`.
- API: `GET /v1/forecasts/{product_id}`, `GET /v1/seller/reorder-suggestions` (seller-center, tool agent).
- Kế hoạch khuyến mãi tương lai (từ promotion) là covariate → dự báo phản ánh khuyến mãi đã lên lịch.

## 5. ML/AI (lớp 3)
- Metric: WQL trung bình của p10/p50/p90, MASE (chia cho sai số seasonal naive trên phần học), tỉ lệ đáp ứng đủ hàng. Báo riêng hai nhóm.
- Ngưỡng ra production: cả khoảng tin cậy 95% của tỉ số WQL so với seasonal naive nằm dưới 1, ở cả hai nhóm (US-3.5 AC3). Nhóm không có model nào đạt thì dùng seasonal naive.

### 5.1 Kết quả backtest (25/12/2026)
Trong ngoặc là khoảng tin cậy 95%, bootstrap 1.000 lần theo sản phẩm. "Đáp ứng" = phần nhu cầu 14 ngày có hàng để bán khi mọi model cùng ôm tổng hàng bằng 1,5 lần nhu cầu.

**Bán đều** (2.342–2.624 sản phẩm mỗi điểm cắt, 598.307 lượt)

| Mô hình | WQL | Tỉ số so với naive | Điểm cắt thắng | MASE | Đáp ứng |
|---|---|---|---|---|---|
| Seasonal naive | 0,446 [0,437–0,454] | 1 | — | 0,980 [0,972–0,988] | 0,970 [0,965–0,974] |
| Croston | 0,343 [0,337–0,349] | 0,769 [0,764–0,775] | 8/8 | 0,737 [0,729–0,743] | 0,982 [0,980–0,984] |
| TSB | 0,342 [0,336–0,348] | 0,767 [0,763–0,772] | 8/8 | 0,736 [0,730–0,743] | 0,983 [0,980–0,985] |
| LightGBM quantile | 0,340 [0,334–0,346] | 0,763 [0,758–0,768] | 8/8 | 0,733 [0,726–0,739] | 0,982 [0,979–0,985] |
| **LightGBM Tweedie** | **0,338** [0,332–0,344] | 0,759 [0,754–0,763] | 8/8 | 0,729 [0,722–0,735] | 0,984 [0,981–0,986] |
| Chronos-2 | 0,347 [0,341–0,354] | 0,780 [0,776–0,784] | 8/8 | 0,753 [0,747–0,759] | 0,983 [0,981–0,986] |

**Bán thưa** (17.095–17.557 sản phẩm mỗi điểm cắt, 443.930 lượt)

| Mô hình | WQL | Tỉ số so với naive | Điểm cắt thắng | MASE | Đáp ứng |
|---|---|---|---|---|---|
| Seasonal naive | 0,936 [0,930–0,943] | 1 | — | 0,972 [0,961–0,984] | 0,875 [0,871–0,878] |
| Croston | 0,653 [0,650–0,656] | 0,697 [0,695–0,700] | 8/8 | 0,604 [0,596–0,611] | 0,842 [0,838–0,846] |
| TSB | 0,659 [0,656–0,663] | 0,704 [0,702–0,707] | 8/8 | 0,605 [0,598–0,612] | 0,830 [0,826–0,834] |
| LightGBM quantile | 0,649 [0,646–0,653] | 0,693 [0,691–0,696] | 8/8 | 0,605 [0,597–0,611] | **0,876** [0,873–0,880] |
| **LightGBM Tweedie** | **0,643** [0,640–0,646] | 0,687 [0,684–0,689] | 8/8 | 0,602 [0,594–0,608] | 0,861 [0,858–0,865] |
| Chronos-2 | 0,689 [0,676–0,711] | 0,736 [0,723–0,759] | 8/8 | 0,621 [0,612–0,629] | 0,862 [0,859–0,865] |
| *Luôn đoán 0 (mốc đọc số)* | 1,000 | 1,068 [1,061–1,075] | 1/8 | 0,617 [0,610–0,624] | 0 |

Đọc kết quả:
- **Chọn LightGBM Tweedie cho cả hai nhóm:** WQL thấp nhất và thắng seasonal naive ở cả 8 điểm cắt.
- **Hàng bán đều: các model gần ngang nhau.** Croston và TSB chạy dưới 1 giây chỉ kém Tweedie 1–2%. Seasonal naive là mốc dễ thắng vì nó chỉ dựa vào một ngày.
- **Hàng bán thưa: MASE gần như không nói gì.** Luôn đoán 0 đã được 0,617, model chọn được 0,602. Phần hơn nằm ở p90, không ở p50.
- **Hạng theo sai số khác hạng theo mức phục vụ** ở nhóm bán thưa: cùng lượng hàng, LightGBM quantile đáp ứng 0,876, Tweedie 0,861, seasonal naive cũng 0,875. Tiêu chí chọn là WQL (AC3) nên giữ Tweedie; nếu mục tiêu là ít hết hàng thì quantile đáng cân nhắc.
- **Chronos-2 thua LightGBM Tweedie** ở cả hai nhóm và lâu hơn nhiều. Nó còn có lúc ngoại suy quá đà: một sản phẩm tăng từ 0 lên 39/ngày trong 5 ngày được dự báo p90 tới 7.212/ngày (thực tế khoảng 41); riêng món này đẩy WQL nhóm bán thưa ở điểm cắt cuối từ 0,673 lên 0,755. Zero-shot, không covariate; chưa thử fine-tune.
- Khoảng tin cậy đo dao động giữa sản phẩm, không đo dao động giữa các năm: 8 điểm cắt chỉ phủ 7 tháng. Model được chọn trên chính 8 điểm này, nên con số của nó hơi lạc quan.

**Tính lượng nhập từ p90 ngày** (LightGBM Tweedie, nhu cầu cả 14 ngày):

| Cách tính | Nhóm | Đáp ứng | Lần nhập không thiếu cái nào | Hàng / nhu cầu |
|---|---|---|---|---|
| Cộng p90 từng ngày | Bán đều | 0,995 | 0,991 | 1,91 |
| Cộng p90 từng ngày | Bán thưa | 0,925 | 0,853 | 2,98 |
| Tổng p50 + √Σ(p90 − p50)² | Bán đều | 0,939 | 0,762 | 1,16 |
| Tổng p50 + √Σ(p90 − p50)² | Bán thưa | 0,753 | 0,685 | 1,05 |

Tổng các p90 ngày **không phải** p90 của tổng: với hàng bán đều nó thừa (đủ hàng 99% thay vì 90%), với hàng bán rất thưa nó thiếu. Ở lần chạy 25/12/2026, 7.340 sản phẩm có p90 bằng 0 cả 14 ngày nên đề xuất nhập sẽ bằng 0, dù đoạn thật tương ứng vẫn bán tổng cộng 4.244 cái. Giao diện cần nói rõ, hoặc đặt mức tồn tối thiểu cho nhóm này.

- **Giới hạn dữ liệu:** nhu cầu lịch sử dùng **số review/ngày của Amazon làm tín hiệu thay cho lượng bán** (không phải ai mua cũng review) — chuỗi dài nhiều năm nên học được mùa vụ; REES46 (ánh xạ nhiều-một, ~1–2 tháng) và đơn sống bổ sung phần gần. Không có lịch sử giá Amazon → covariate giá chỉ có từ khi hệ thống chạy. Ghi rõ trong mọi báo cáo.
- Kết quả backtest ghi ra `data/forecast/backtest/report-report.json`; log MLflow chưa làm.

## 6. Vận hành (lớp 4)
- Thời gian cho toàn catalog (khoảng 19.800 sản phẩm × 14 ngày) trên máy dev, 12 luồng CPU dùng 6, máy đang chạy việc khác:

| Mô hình | Thời gian (train + dự báo) | Đỉnh RAM |
|---|---|---|
| Seasonal naive, Croston, TSB | dưới 1 giây | 0,5 GB |
| LightGBM Tweedie | trung bình 46 giây | 0,7 GB |
| LightGBM quantile (3 model) | trung bình 97 giây | 0,7 GB |
| Chronos-2, 256 ngày ngữ cảnh | trung bình 13 phút 19 giây | 1,1 GB |

  Chronos-2 với 512 hoặc 1.024 ngày ngữ cảnh chậm hơn 2–3 lần mà WQL chênh dưới 1% (đo trên 1.024 sản phẩm ở một điểm cắt chỉnh tham số).
- Cảnh báo khi job hằng ngày lỗi hoặc sai số tuần gần nhất tăng > 30% so với backtest.

## 7. Bảo mật và quyền riêng tư
Dữ liệu tổng hợp theo sản phẩm/ngày, không có thông tin người dùng. Người bán chỉ xem dự báo sản phẩm của mình.

## 8. Phương án đã cân nhắc
- Fine-tune Chronos-2 trên dữ liệu dự án: zero-shot thua LightGBM Tweedie 3–7% WQL; chưa thử.
- Chronos-3: có cỡ nhỏ hơn cho CPU (25M, 46M tham số) nhưng chưa đánh giá.
- Prophet: không đưa vào vì đã có hai baseline và một foundation model.

- Đã đo ở mục 5.1, theo đề xuất của [PRODUCT_RESEARCH_4](../../PRODUCT_RESEARCH_4.md) mục 6: thêm baseline Croston/TSB cho nhóm bán thưa; thử hàm mất mát Tweedie cho p90; ngoài WQL, so mô hình theo tỉ lệ đáp ứng đủ hàng, vì hạng theo sai số có thể ngược với hạng theo mức phục vụ.

## 9. Câu hỏi mở
- Lead time mặc định khi người bán chưa nhập: đề xuất 7 ngày.

## 10. Nguồn
[Chronos-2 model card](https://huggingface.co/amazon/chronos-2) 📗 · [PRODUCT_RESEARCH mục 6](../../PRODUCT_RESEARCH.md) (Chronos, Chronos-2 — đã đọc ở đợt research).
