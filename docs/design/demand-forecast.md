# Design doc: demand-forecast

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 3 · Service: forecast
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [data-foundation](data-foundation.md), [seller-center](seller-center.md), [promotion-uplift](promotion-uplift.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục 6](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Người bán cần biết sắp bán bao nhiêu để nhập hàng (P3). Dữ liệu: lượt mua hằng ngày theo sản phẩm từ REES46 đã ánh xạ (backfill) + đơn thật (simulator), cùng giá và lịch khuyến mãi.
PRODUCT_RESEARCH mục 6 chọn hướng: baseline seasonal naive → LightGBM có đặc trưng lịch → Chronos-2 zero-shot có covariate. Kiểm lại model card (12/2026): Chronos-2 giấy phép Apache-2.0, chạy được cả CPU và GPU; covariate quá khứ đặt trong `context_df`, covariate biết trước tương lai đặt trong `future_df` truyền vào `Chronos2Pipeline.predict_df`; context tối đa 8.192, độ dài dự báo tối đa 1.024; đầu ra theo `quantile_levels` ([model card](https://huggingface.co/amazon/chronos-2) 📗). Trang ghi số tham số không nhất quán (0,1B ở tiêu đề, 120M ở mô tả).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** dự báo 14 ngày theo sản phẩm có khoảng (p10/p50/p90); tốt hơn seasonal naive trên backtest; đề xuất nhập hàng; chạy được bằng CPU.
- **Không phải:** tối ưu tồn kho đa kho, lead time thật của nhà cung cấp (dùng tham số người bán nhập).

## 3. Sản phẩm (lớp 1)
Trang Tồn kho (seller-center): biểu đồ bán 60 ngày + dự báo 14 ngày có dải p10–p90; cảnh báo "có thể hết hàng trong N ngày"; đề xuất nhập = nhu cầu p90 trong (lead time + chu kỳ nhập) − tồn khả dụng. Nói rõ là **dự báo trên dữ liệu mô phỏng**.
Metric: tỉ lệ ngày hết hàng, tỉ lệ đề xuất nhập được chấp nhận.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu
dbt `fct_daily_product_demand(product_id, date, units, source, avg_price_cents, promo_flag, in_stock_flag)` từ: số review/ngày của Amazon (`source=amazon_review_proxy`, nhiều năm), purchase REES46 đã ánh xạ và `order.*` sống. Ngày hết hàng đánh dấu `in_stock_flag=0` (bán 0 vì không có hàng ≠ không có nhu cầu) → loại khỏi tính sai số.

### 4.2 Mô hình
| Mô hình | Đầu vào | Vai trò |
|---|---|---|
| Seasonal naive (chu kỳ 7) | units | Baseline bắt buộc |
| LightGBM | lag, rolling mean, thứ, ngày lễ VN, giá, promo | Baseline học máy |
| Chronos-2 zero-shot | units (`context_df`) + giá, promo quá khứ; giá/promo kế hoạch (`future_df`) | Ứng viên chính |
Chọn model theo **backtest rolling-origin** (8 điểm cắt, mỗi điểm dự báo 14 ngày), theo nhóm sản phẩm (bán đều / bán thưa).

### 4.3 Phục vụ
- Job hằng ngày (Airflow) dự báo mọi sản phẩm còn bán → bảng `forecasts(product_id, run_date, horizon_date, p10, p50, p90, model_version)` trong `forecast_db`.
- API: `GET /v1/forecasts/{product_id}`, `GET /v1/seller/reorder-suggestions` (seller-center, tool agent).
- Kế hoạch khuyến mãi tương lai (từ promotion) là covariate → dự báo phản ánh khuyến mãi đã lên lịch.

## 5. ML/AI (lớp 3)
- Metric: WQL (theo quantile) và MASE so với seasonal naive (như PRODUCT_RESEARCH mục 6); báo riêng nhóm bán thưa.
- Ngưỡng ra production: tốt hơn seasonal naive trên WQL ở cả hai nhóm (EVAL_PLAN).
- **Giới hạn dữ liệu:** nhu cầu lịch sử dùng **số review/ngày của Amazon làm tín hiệu thay cho lượng bán** (không phải ai mua cũng review) — chuỗi dài nhiều năm nên học được mùa vụ; REES46 (ánh xạ nhiều-một, ~1–2 tháng) và đơn sống bổ sung phần gần. Không có lịch sử giá Amazon → covariate giá chỉ có từ khi hệ thống chạy. Ghi rõ trong mọi báo cáo.
- Log MLflow: model, cửa sổ backtest, metric theo nhóm.

## 6. Vận hành (lớp 4)
- CPU: đo thời gian dự báo toàn catalog bằng Chronos-2 trên máy dev; nếu quá lâu → chỉ chạy Chronos-2 cho sản phẩm bán đều, LightGBM cho phần còn lại.
- Cảnh báo khi job hằng ngày lỗi hoặc sai số tuần gần nhất tăng > 30% so với backtest.

## 7. Bảo mật và quyền riêng tư
Dữ liệu tổng hợp theo sản phẩm/ngày, không có thông tin người dùng. Người bán chỉ xem dự báo sản phẩm của mình.

## 8. Phương án đã cân nhắc
- Fine-tune Chronos-2 trên dữ liệu dự án: chưa cần khi zero-shot chưa được đo; dữ liệu ngắn.
- Prophet: không đưa vào vì đã có hai baseline và một foundation model.

- Đề xuất khi làm, chưa đo ([PRODUCT_RESEARCH_4](../../PRODUCT_RESEARCH_4.md) mục 6): thêm baseline Croston/TSB cho nhóm bán thưa; thử hàm mất mát Tweedie cho p90; ngoài WQL, so mô hình theo tỉ lệ đáp ứng đủ hàng, vì hạng theo sai số có thể ngược với hạng theo mức phục vụ.

## 9. Câu hỏi mở
- Lead time mặc định khi người bán chưa nhập: đề xuất 7 ngày.

## 10. Nguồn
[Chronos-2 model card](https://huggingface.co/amazon/chronos-2) 📗 · [PRODUCT_RESEARCH mục 6](../../PRODUCT_RESEARCH.md) (Chronos, Chronos-2 — đã đọc ở đợt research).
