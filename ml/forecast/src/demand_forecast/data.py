"""Bảng nhu cầu ngày: số review/ngày theo sản phẩm, và chia nhóm bán đều / bán thưa.

    python -m demand_forecast.data --interactions <gold/fct_user_item_interactions> --out <thư mục>

Đọc parquet theo lô nên bộ nhớ chỉ tốn một ma trận int16 (sản phẩm × ngày, ~60 MB).
Quy ước điểm cắt trong cả package: `cut` là chỉ số ngày **đầu tiên chưa biết**; mọi thứ dùng để
dự báo chỉ được đọc `units[:, :cut]`.
"""

import argparse
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

EPOCH = date(1970, 1, 1)
START = date(2019, 1, 1)
# Từ tháng 4/2023 tập dữ liệu bị cắt dần (không phải nhu cầu giảm), nên dừng ở đây
END = date(2023, 2, 28)
SOURCE = "amazon_review_proxy"
MIN_HISTORY = 30  # US-3.5 AC1
YEAR = 364  # bội của 7 để giữ thứ trong tuần
REGULAR_RATE = 1.0


@dataclass
class Demand:
    product_ids: np.ndarray
    units: np.ndarray  # (sản phẩm, ngày) int16, cột 0 = `start`
    first: np.ndarray  # chỉ số ngày có review đầu tiên, âm nếu trước `start`
    start: date = START

    def index(self, day: date) -> int:
        return (day - self.start).days

    def day(self, index: int) -> date:
        return self.start + timedelta(days=int(index))

    @property
    def days(self) -> int:
        return self.units.shape[1]

    def age(self, cut: int) -> np.ndarray:
        """Số ngày lịch sử trước điểm cắt."""
        return cut - self.first

    def eligible(self, cut: int) -> np.ndarray:
        return self.age(cut) >= MIN_HISTORY

    def rate(self, cut: int) -> np.ndarray:
        """Số bán trung bình/ngày trong 364 ngày trước điểm cắt (hàng mới: từ ngày đầu tiên)."""
        window = np.clip(self.age(cut), 1, min(YEAR, cut))
        return self.units[:, max(0, cut - YEAR):cut].sum(1) / window

    def regular(self, cut: int) -> np.ndarray:
        """True = bán đều, False = bán thưa. Chỉ nhìn dữ liệu trước điểm cắt."""
        return self.rate(cut) >= REGULAR_RATE


def build(interactions: Path, start: date = START, end: date = END, batch: int = 500_000) -> Demand:
    files = sorted(Path(interactions).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"Không có parquet trong {interactions}")
    offset, days = (start - EPOCH).days, (end - start).days + 1
    codes: dict[str, int] = {}
    units = np.zeros((1024, days), np.int16)
    first = np.full(1024, days, np.int64)
    for file in files:
        for rows in pq.ParquetFile(file).iter_batches(batch, columns=["product_id", "ts"]):
            day = pc.cast(rows.column(1), pa.date32(), safe=False).cast(pa.int32()).to_numpy() - offset
            ids = rows.column(0).dictionary_encode()
            row_of = np.array([codes.setdefault(p, len(codes)) for p in ids.dictionary.to_pylist()])
            while len(codes) > len(units):
                units = np.concatenate([units, np.zeros_like(units)])
                first = np.concatenate([first, np.full(len(first), days, np.int64)])
            row = row_of[ids.indices.to_numpy()]
            keep = day < days
            np.minimum.at(first, row[keep], day[keep])
            keep &= day >= 0
            np.add.at(units, (row[keep], day[keep]), 1)
    names = np.array(list(codes))
    order = np.argsort(names)
    order = order[first[order] < days]  # bỏ sản phẩm chỉ có review sau ngày kết thúc
    return Demand(names[order], units[order], first[order], start)


def save(demand: Demand, out: Path) -> None:
    """`fct_daily_product_demand.parquet` chỉ ghi ngày có bán; ngày vắng nghĩa là 0."""
    out.mkdir(parents=True, exist_ok=True)
    row, day = np.nonzero(demand.units)
    base = (demand.start - EPOCH).days
    table = pa.table({
        "product_id": pa.DictionaryArray.from_arrays(row.astype(np.int32), demand.product_ids),
        "date": pa.array((day + base).astype(np.int32)).cast(pa.date32()),
        "units": pa.array(demand.units[row, day].astype(np.int32)),
        "source": pa.DictionaryArray.from_arrays(np.zeros(len(row), np.int8), [SOURCE]),
    })
    pq.write_table(table, out / "fct_daily_product_demand.parquet")
    end = demand.days
    pq.write_table(pa.table({
        "product_id": demand.product_ids,
        "first_date": pa.array((demand.first + base).astype(np.int32)).cast(pa.date32()),
        "rate_364d": demand.rate(end),
        "demand_group": np.where(demand.regular(end), "regular", "sparse"),
    }), out / "products.parquet")
    (out / "demand.json").write_text(json.dumps(
        {"start": str(demand.start), "end": str(demand.day(end - 1)), "source": SOURCE}))


def load(path: Path) -> Demand:
    meta = json.loads((path / "demand.json").read_text())
    start, end = date.fromisoformat(meta["start"]), date.fromisoformat(meta["end"])
    base = (start - EPOCH).days
    products = pq.read_table(path / "products.parquet", columns=["product_id", "first_date"])
    names = np.array(products["product_id"].to_pylist())
    first = products["first_date"].cast(pa.int32()).to_numpy().astype(np.int64) - base
    units = np.zeros((len(names), (end - start).days + 1), np.int16)
    table = pq.ParquetFile(path / "fct_daily_product_demand.parquet")
    for rows in table.iter_batches(1_000_000, columns=["product_id", "date", "units"]):
        ids = rows.column(0).dictionary_encode() if not pa.types.is_dictionary(rows.column(0).type) else rows.column(0)
        row_of = np.searchsorted(names, np.array(ids.dictionary.to_pylist()))
        day = rows.column(1).cast(pa.int32()).to_numpy() - base
        units[row_of[ids.indices.to_numpy()], day] = rows.column(2).to_numpy()
    return Demand(names, units, first, start)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interactions", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("data/forecast/demand"))
    args = parser.parse_args()
    demand = build(args.interactions)
    save(demand, args.out)
    regular = demand.regular(demand.days)
    print(f"{len(regular)} sản phẩm, {int(demand.units.sum())} lượt từ {demand.start} tới "
          f"{demand.day(demand.days - 1)}; bán đều {int(regular.sum())}, bán thưa {int((~regular).sum())}")


if __name__ == "__main__":
    main()
