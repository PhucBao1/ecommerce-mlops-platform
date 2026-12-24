"""Nạp tồn kho ban đầu (mô phỏng, do catalog-import sinh ra). Biến thể đã có thì giữ nguyên số hiện tại.

    python -m cart_order.load_stock --file data/dev/initial_stock.csv
"""

import argparse
import csv
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from cart_order.db import db
from cart_order.models import Stock
from cart_order.stock import emit


def load(path: Path, batch: int = 500) -> int:
    with path.open(newline="") as f:
        rows = [{"variant_id": r["variant_id"], "on_hand": int(r["on_hand"])} for r in csv.DictReader(f)]
    created = 0
    for i in range(0, len(rows), batch):
        with db.factory() as session, session.begin():
            new = session.execute(insert(Stock).values(rows[i:i + batch]).on_conflict_do_nothing()
                                  .returning(Stock.variant_id, Stock.on_hand, Stock.version)).all()
            for variant_id, on_hand, version in new:
                emit(session, "adjusted", variant_id, on_hand, on_hand, version)
            created += len(new)
    return created


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, required=True)
    print({"created": load(parser.parse_args().file)})
