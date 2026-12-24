"""Job `review-import`: review Amazon của các sản phẩm đang bán → review_db. Chạy lại được.

    python -m review.importer --file /data/reviews.parquet

File đã che SĐT/email/link và chọn tối đa 50 review mỗi sản phẩm lúc tạo mẫu (make_dev_sample).
Không phát event: đây là dữ liệu có sẵn, điểm sao Amazon đã nằm trong catalog.
"""

import argparse
from pathlib import Path

import pyarrow.parquet as pq
from ecom_common.logging import setup_json_logging
from sqlalchemy import text

from review.db import db
from review.text import display_name

COLUMNS = ("id", "product_id", "user_id", "rating", "title", "content", "language", "is_verified_purchase",
           "helpful_votes", "source", "display_name", "status", "created_at")


def _row(r: dict) -> tuple:
    return (f"rev_az_{r['review_id']}", f"prd_{r['parent_asin'].lower()}", r["user_id"], r["rating"], r["title"] or "",
            r["content"], "en", r["verified_purchase"], r["helpful_votes"], "amazon_import",
            display_name(r["user_id"]), "PUBLISHED", r["ts"])


def run_import(file: Path, *, batch: int = 20_000) -> dict:
    read = added = 0
    names = ", ".join(COLUMNS)
    with db.engine.begin() as conn:
        cursor = conn.connection.cursor()
        cursor.execute("CREATE TEMP TABLE incoming (LIKE reviews INCLUDING DEFAULTS) ON COMMIT DROP")
        for rows in pq.ParquetFile(file).iter_batches(batch):
            with cursor.copy(f"COPY incoming ({names}) FROM STDIN") as copy:
                for r in rows.to_pylist():
                    if r["content"] and 1 <= r["rating"] <= 5:
                        copy.write_row(_row(r))
                        read += 1
            added += conn.execute(text(
                f"INSERT INTO reviews ({names}) SELECT {names} FROM incoming ON CONFLICT DO NOTHING")).rowcount
            cursor.execute("TRUNCATE incoming")
    return {"read": read, "added": added, "existing": read - added}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, required=True)
    args = parser.parse_args()
    setup_json_logging()
    print(run_import(args.file))


if __name__ == "__main__":
    main()
