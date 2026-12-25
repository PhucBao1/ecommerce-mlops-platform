# Dự báo nhu cầu 14 ngày (US-3.5)

Nhu cầu là số review/ngày của Amazon, tín hiệu thay cho lượng bán. Thiết kế, số đo và giới hạn: [demand-forecast](../../docs/design/demand-forecast.md).

```bash
make forecast-backtest                        # bảng nhu cầu ngày + backtest 8 điểm cắt (vài giờ CPU)
make forecast ARGS="--run-date 2026-12-25"    # → data/forecast/forecasts.parquet
make test PKG=forecast-ml
```

`forecasts.parquet`: `product_id, run_date, horizon_date, p10, p50, p90, model_version`. Phân vị là của **từng ngày**; tổng p90 của 14 ngày không phải p90 của tổng (mục 5.1 trong design doc).
