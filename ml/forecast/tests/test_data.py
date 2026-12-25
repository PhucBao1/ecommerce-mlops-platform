from datetime import date, datetime

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from demand_forecast.data import Demand, build, load, save


def interactions(tmp_path, rows):
    path = tmp_path / "gold"
    path.mkdir()
    for i, part in enumerate(rows):
        pq.write_table(pa.table({
            "product_id": [p for p, _ in part],
            "ts": pa.array([datetime.fromisoformat(t) for _, t in part], pa.timestamp("ns")),
        }), path / f"part-{i}.parquet")
    return path


def test_build_counts_per_utc_day_and_stops_at_the_end_date(tmp_path):
    path = interactions(tmp_path, [
        [("B", "2023-02-27T00:00:00"), ("A", "2023-02-27T23:59:59"), ("A", "2015-05-01T10:00:00")],
        [("A", "2023-02-27T01:00:00"), ("A", "2023-03-01T00:00:00"), ("C", "2023-04-02T00:00:00")],
    ])
    demand = build(path)
    assert list(demand.product_ids) == ["A", "B"]  # C chỉ có review sau 28/02/2023
    assert demand.day(demand.days - 1) == date(2023, 2, 28)
    assert demand.units[:, -2].tolist() == [2, 1]
    assert demand.units.sum() == 3
    assert demand.first[0] == demand.index(date(2015, 5, 1)) < 0  # tuổi tính cả trước 2019


def test_table_round_trip(tmp_path, demand):
    save(demand, tmp_path)
    again = load(tmp_path)
    assert (again.units == demand.units).all()
    assert (again.first == demand.first).all()
    assert list(again.product_ids) == list(demand.product_ids)
    table = pq.read_table(tmp_path / "fct_daily_product_demand.parquet")
    assert table.column_names == ["product_id", "date", "units", "source"]
    assert set(table["source"].to_pylist()) == {"amazon_review_proxy"}


def test_groups_do_not_look_past_the_cutoff(demand):
    """US-3.5 AC3: nhóm bán đều / bán thưa chỉ theo dữ liệu trước điểm cắt."""
    before = demand.regular(600)
    changed = Demand(demand.product_ids, demand.units.copy(), demand.first)
    changed.units[:, 600:] = 500
    assert (changed.regular(600) == before).all()
    assert before[:20].all() and not before[20:].any()


def test_new_product_rate_uses_its_own_age():
    units = np.zeros((1, 700), np.int16)
    units[0, 650:] = 2
    assert Demand(np.array(["N"]), units, np.array([650])).rate(700)[0] == 2
