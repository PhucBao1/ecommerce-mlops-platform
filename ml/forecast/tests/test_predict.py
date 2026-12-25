from datetime import date, timedelta

import numpy as np

from demand_forecast.data import END, START, Demand
from demand_forecast.predict import SCHEMA, date_shift, predict

DAYS = (END - START).days + 1


def test_dates_shift_by_whole_364_day_years():
    """US-3.5 AC1: dời theo bội 364 để giữ thứ trong tuần."""
    demand = Demand(np.array(["A"]), np.zeros((1, DAYS), np.int16), np.array([0]))
    assert date_shift(date(2026, 12, 25), demand) == 1456
    assert date_shift(date(2023, 3, 1), demand) == 0
    assert date_shift(date(2023, 3, 2), demand) == 364
    today = date(2026, 12, 25)
    assert (today - timedelta(days=1456)).weekday() == today.weekday()


def test_forecast_table(demand, pipeline):
    """US-3.5 AC1: p10/p50/p90 cho 14 ngày; dưới 30 ngày lịch sử thì không có dòng nào."""
    run_date = demand.day(demand.days) + timedelta(days=2 * 364)
    table = predict(demand, run_date, {"regular": "chronos2", "sparse": None}, pipeline=pipeline)
    assert table.schema == SCHEMA
    rows = table.to_pylist()
    assert "P059" not in {r["product_id"] for r in rows}
    assert len(rows) == 59 * 14
    first = [r for r in rows if r["product_id"] == "P000"]
    assert [r["horizon_date"] for r in first] == [run_date + timedelta(days=h) for h in range(14)]
    assert {r["run_date"] for r in rows} == {run_date}
    assert all(0 <= r["p10"] <= r["p50"] <= r["p90"] for r in rows)
    assert first[0]["model_version"].startswith("chronos-2@")
    assert rows[-1]["model_version"].startswith("seasonal_naive@")


def test_forecast_inside_the_data_uses_only_earlier_days(demand):
    """US-3.5 AC3: chạy với run_date nằm giữa dữ liệu, phần sau run_date không ảnh hưởng."""
    changed = Demand(demand.product_ids, demand.units.copy(), demand.first)
    changed.units[:, 600:] = 77
    choice = {"regular": "tsb", "sparse": "croston"}
    assert predict(demand, demand.day(600), choice).equals(predict(changed, demand.day(600), choice))
