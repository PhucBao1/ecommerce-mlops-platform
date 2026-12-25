"""Dự báo 14 ngày cho cả catalog, xuất parquet cho service `forecast` (US-3.5 AC1).

    python -m demand_forecast.predict --demand data/forecast/demand --choice data/forecast/backtest/report-report.json \
        --out data/forecast/forecasts.parquet [--run-date 2026-12-25]

Dữ liệu dừng ở 28/02/2023 nên ngày được dời theo bội của 364 ngày (giữ thứ trong tuần, gần đúng
mùa trong năm): chạy ngày 25/12/2026 dùng lịch sử tới hết 29/12/2022. `run_date` là ngày đầu tiên
của 14 ngày dự báo; mọi ngày trước đó coi như đã biết.
"""

import argparse
import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from demand_forecast import HORIZON
from demand_forecast.backtest import MODELS, REFERENCE, forecast
from demand_forecast.data import YEAR, Demand, load

SCHEMA = pa.schema([
    ("product_id", pa.string()), ("run_date", pa.date32()), ("horizon_date", pa.date32()),
    ("p10", pa.float32()), ("p50", pa.float32()), ("p90", pa.float32()), ("model_version", pa.string()),
])


def date_shift(run_date: date, demand: Demand) -> int:
    """Bội nhỏ nhất của 364 đưa `run_date` về trong (hoặc ngay sau) khoảng có dữ liệu."""
    beyond = (run_date - demand.day(demand.days)).days
    return YEAR * max(0, -(-beyond // YEAR))


def version(model: str, demand: Demand, cut: int) -> str:
    if model == "chronos2":
        from demand_forecast.chronos2 import CONTEXT, REVISION

        return f"chronos-2@{REVISION[:8]}-ctx{CONTEXT}"
    return f"{model}@{demand.day(cut)}"  # train/tính lại tới ngày nguồn này


def predict(demand: Demand, run_date: date, choice: dict[str, str | None], **options) -> pa.Table:
    cut = demand.index(run_date) - date_shift(run_date, demand)
    if cut < YEAR:
        raise ValueError(f"{run_date} quá sớm: cần ít nhất {YEAR} ngày lịch sử trước đó")
    eligible, regular = demand.eligible(cut), demand.regular(cut)
    # Nhóm không có model nào thắng thì dùng chính seasonal naive
    model_of = {group: choice.get(group) or REFERENCE for group in ("regular", "sparse")}
    values = np.zeros((len(demand.units), HORIZON, 3), np.float32)
    versions = np.empty(len(demand.units), object)
    for model in sorted(set(model_of.values())):
        mask = eligible & ((regular & (model_of["regular"] == model)) | (~regular & (model_of["sparse"] == model)))
        values[mask] = forecast(model, demand, cut, **options)[mask]
        versions[mask] = version(model, demand, cut)
    rows = np.flatnonzero(eligible)
    flat = values[rows].reshape(-1, 3)
    return pa.table([
        pa.array(np.repeat(demand.product_ids[rows], HORIZON).tolist(), pa.string()),
        pa.array([run_date] * len(flat), pa.date32()),
        pa.array([run_date + timedelta(days=h) for h in range(HORIZON)] * len(rows), pa.date32()),
        *(pa.array(flat[:, q]) for q in range(3)),
        pa.array(np.repeat(versions[rows], HORIZON).tolist(), pa.string()),
    ], schema=SCHEMA)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demand", type=Path, default=Path("data/forecast/demand"))
    parser.add_argument("--choice", type=Path, default=Path("data/forecast/backtest/report-report.json"))
    parser.add_argument("--regular-model", choices=MODELS, help="ghi đè lựa chọn của backtest")
    parser.add_argument("--sparse-model", choices=MODELS)
    parser.add_argument("--run-date", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--out", type=Path, default=Path("data/forecast/forecasts.parquet"))
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    override = {"regular": args.regular_model, "sparse": args.sparse_model}
    choice = {} if all(override.values()) else json.loads(args.choice.read_text())["choice"]
    choice |= {group: model for group, model in override.items() if model}
    demand, started = load(args.demand), time.perf_counter()
    table = predict(demand, args.run_date, choice, threads=args.threads)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, args.out)
    print(f"{table.num_rows // HORIZON} sản phẩm, bỏ {len(demand.units) - table.num_rows // HORIZON} chưa đủ 30 ngày, "
          f"dời {date_shift(args.run_date, demand)} ngày, {choice}, {time.perf_counter() - started:.0f}s → {args.out}")


if __name__ == "__main__":
    main()
