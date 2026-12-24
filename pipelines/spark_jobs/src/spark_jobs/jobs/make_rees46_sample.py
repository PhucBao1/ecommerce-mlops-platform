"""Tạo mẫu hành vi REES46 tháng 11/2019, đọc luồng và không lưu file thô (ADR-0016, data-foundation 4.3).

    python -m spark_jobs.jobs.make_rees46_sample --out data/dev/rees46_events.parquet --pct 5

Giữ trọn mọi event của một phần người dùng (chọn theo băm `user_id`), nên phiên và phễu không bị cắt.
Nguồn: REES46 Marketing Platform, https://rees46.com (yêu cầu ghi nguồn khi dùng).
"""

import argparse
import csv
import hashlib
import json
import logging
import os
import time
import zlib
from pathlib import Path
from typing import Iterable, Iterator

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

logger = logging.getLogger("make_rees46_sample")

URL = "https://data.rees46.com/datasets/marketplace/2019-Nov.csv.gz"
HEADER = b"event_time,event_type,product_id,category_id,category_code,brand,price,user_id,user_session"
BATCH = 200_000
SCHEMA = pa.schema([("ts", pa.string()), ("event_type", pa.string()), ("rees46_product_id", pa.string()),
                    ("category_code", pa.string()), ("brand", pa.string()), ("price_cents", pa.int64()),
                    ("user_id", pa.string()), ("session_id", pa.string())])


def read_bytes(url: str, *, attempts: int = 8) -> Iterator[bytes]:
    """Nội dung file theo khối; mất kết nối thì nối lại từ byte đang dở."""
    position = failures = 0
    while True:
        try:
            with requests.get(url, headers={"Range": f"bytes={position}-"}, stream=True, timeout=(15, 60)) as response:
                response.raise_for_status()
                total = int(response.headers["Content-Range"].rsplit("/", 1)[1])
                for block in response.iter_content(1 << 20):
                    position += len(block)
                    failures = 0
                    yield block
            if position >= total:
                return
        except requests.RequestException as exc:
            failures += 1
            if failures >= attempts:
                raise
            logger.warning("Nối lại ở byte %d (lần %d): %s", position, failures, type(exc).__name__)
            time.sleep(min(2**failures, 30))


def gunzip_lines(blocks: Iterable[bytes]) -> Iterator[bytes]:
    inflate, rest = zlib.decompressobj(wbits=31), b""
    for block in blocks:
        lines = (rest + inflate.decompress(block)).split(b"\n")
        rest = lines.pop()
        yield from lines
    if rest:
        yield rest


def in_sample(user_id: bytes, pct: float) -> bool:
    return zlib.crc32(user_id) % 10_000 < pct * 100


def select(lines: Iterable[bytes], pct: float, salt: str, stats: dict) -> Iterator[tuple]:
    if next(iter(lines := iter(lines))) != HEADER:
        raise ValueError("Cột của file nguồn đã đổi")
    for line in lines:
        stats["read"] += 1
        # brand có thể chứa dấu phẩy trong ngoặc kép; user_id đếm từ cuối thì không bị ảnh hưởng
        if not in_sample(line.rsplit(b",", 2)[1], pct):
            continue
        row = next(csv.reader([line.decode()]))
        if len(row) != 9 or not row[8]:
            stats["bad"] += 1
            continue
        ts, kind, product, _, code, brand, price, user, session = row
        stats["kept"] += 1
        yield (ts.removesuffix(" UTC"), kind, product, code or None, brand or None, round(float(price or 0) * 100),
               "usr_rs_" + hashlib.sha256((salt + user).encode()).hexdigest()[:12], session)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pct", type=float, default=5)
    parser.add_argument("--url", default=URL)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    salt = (args.out.parent / ".user_salt").read_text().strip()  # do make_dev_sample sinh
    stats, started = {"read": 0, "kept": 0, "bad": 0}, time.monotonic()
    partial = args.out.with_suffix(".partial")
    batch: list[tuple] = []

    with pq.ParquetWriter(partial, SCHEMA.set(0, pa.field("ts", pa.timestamp("ms")))) as writer:
        def flush() -> None:
            columns = [pa.array(c, t) for c, t in zip(zip(*batch), SCHEMA.types)]
            columns[0] = pc.strptime(columns[0], "%Y-%m-%d %H:%M:%S", "ms")
            writer.write_batch(pa.record_batch(columns, schema=writer.schema))
            batch.clear()
            logger.info("%s, %.0f giây", stats, time.monotonic() - started)

        for row in select(gunzip_lines(read_bytes(args.url)), args.pct, salt, stats):
            batch.append(row)
            if len(batch) == BATCH:
                flush()
        if batch:
            flush()
    os.replace(partial, args.out)  # chỉ có tên thật khi đã đọc hết
    args.out.with_suffix(".json").write_text(json.dumps({**stats, "pct_users": args.pct, "source": args.url}) + "\n")


if __name__ == "__main__":
    main()
