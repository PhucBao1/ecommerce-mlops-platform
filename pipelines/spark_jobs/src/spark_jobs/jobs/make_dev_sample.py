"""Tạo mẫu dev từ Amazon Reviews 2023, đọc luồng từ Hugging Face (ADR-0016, data-foundation 4.1–4.2).

Không lưu file thô. File nguồn chia thành đoạn (HTTP Range), mỗi đoạn lọc xong ghi một file
Parquet rồi mới tính là xong → đứt mạng thì chạy lại chỉ làm các đoạn còn thiếu.

    python -m spark_jobs.jobs.make_dev_sample --out data/dev --size 20000

Bước: meta (ứng viên) → select (chọn, xếp hạng) → reviews (tương tác + review) → merge.
Đầu ra trong <out>/:
    catalog_subset.parquet   sản phẩm, có selected_rank (2.000 sản phẩm đầu = lọc selected_rank <= 2000)
    interactions/*.parquet   user_id (đã băm), parent_asin, rating, ts, verified — mọi review của tập con
    reviews.parquet          tối đa 50 review/sản phẩm, nội dung đã che thông tin liên hệ
    report.json              số dòng đọc/giữ để đưa vào báo cáo dữ liệu
"""

import argparse
import hashlib
import heapq
import html
import json
import logging
import math
import os
import re
import secrets
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Iterator

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

logger = logging.getLogger("make_dev_sample")

BASE_URL = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw"
CATEGORIES = ("Electronics", "Cell_Phones_and_Accessories", "Home_and_Kitchen")
CHUNK_BYTES = 512 * 1024 * 1024
MIN_RATINGS = 20
MIN_FEATURES = 3
MAX_PRICE_CENTS = 1_000_000
PER_BRANCH_CANDIDATES = 1_000  # mỗi đoạn; dư nhiều so với số một nhánh được chọn
REVIEWS_PER_PRODUCT = 50
REVIEWS_PER_CHUNK = 8  # mỗi đoạn giữ trước 8 review/sản phẩm, merge lấy 50 tốt nhất
MAX_REVIEW_CHARS = 5_000


# ------------------------------------------------------------ đọc luồng theo đoạn

def iter_lines(url: str, start: int, end: int, *, attempts: int = 8) -> Iterator[bytes]:
    """Các dòng JSONL **bắt đầu** trong [start, end). Mất kết nối thì nối lại từ byte đang dở."""
    # Lùi 1 byte: nếu byte trước đó là '\n' thì dòng tại `start` là dòng trọn vẹn của đoạn này
    position = max(start - 1, 0)
    skip_first = start > 0
    line_start = position
    buffer = b""
    failures = 0
    while True:
        try:
            with requests.get(url, headers={"Range": f"bytes={position}-"}, stream=True,
                              timeout=(15, 60)) as response:
                if response.status_code == 416:
                    break
                response.raise_for_status()
                for block in response.iter_content(1 << 20):
                    position += len(block)
                    failures = 0
                    lines = (buffer + block).split(b"\n")
                    buffer = lines.pop()
                    for line in lines:
                        begin, line_start = line_start, line_start + len(line) + 1
                        if skip_first:
                            skip_first = False
                            continue
                        if begin >= end:
                            return
                        yield line
            break
        except requests.RequestException as exc:
            failures += 1
            if failures >= attempts:
                raise
            logger.warning("Nối lại ở byte %d (lần %d): %s", position, failures, type(exc).__name__)
            time.sleep(min(2**failures, 30))
    if buffer and not skip_first and line_start < end:
        yield buffer


def file_size(url: str) -> int:
    response = requests.head(url, allow_redirects=True, timeout=30)
    response.raise_for_status()
    return int(response.headers["Content-Length"])


# ------------------------------------------------------------ làm sạch

_TAG = re.compile(r"<[^>]{1,200}>")
_SPACE = re.compile(r"\s+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_PHONE = re.compile(r"(?<![\w.$])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\w)")


def clean_text(value: str) -> str:
    return _SPACE.sub(" ", _TAG.sub(" ", html.unescape(value or ""))).strip()


def mask_contacts(value: str) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", _URL.sub("[link]", value)))


def hash_user(salt: str, user_id: str) -> str:
    return "usr_az_" + hashlib.sha256((salt + user_id).encode()).hexdigest()[:12]


def parse_price_cents(value) -> int | None:
    """Giá có thể là số, "12.99" hoặc "from 12.99"; giá "từ…" không phải giá bán → bỏ."""
    try:
        cents = round(float(str(value).replace("$", "").replace(",", "")) * 100)
    except ValueError:
        return None
    return cents if 0 < cents <= MAX_PRICE_CENTS else None


def to_product(raw: dict) -> dict | None:
    """Điều kiện chọn ở data-foundation 4.2 bước 1; None nếu không đạt."""
    price_cents = parse_price_cents(raw.get("price"))
    title = clean_text(raw.get("title"))
    features = [f for f in (clean_text(x) for x in raw.get("features") or []) if f]
    images = [i.get("hi_res") or i.get("large") for i in raw.get("images") or []]
    images = [i for i in images if i]
    path = [clean_text(c) for c in raw.get("categories") or []]
    if (price_cents is None or not title or len(features) < MIN_FEATURES or not images
            or len(path) < 2 or (raw.get("rating_number") or 0) < MIN_RATINGS):
        return None
    details = raw.get("details") or {}
    if isinstance(details, str):
        details = json.loads(details)
    store = clean_text(raw.get("store"))
    return {
        "parent_asin": raw["parent_asin"],
        "title": title[:500],
        "brand": clean_text(str(details.get("Brand") or store)) or None,
        "store": store or None,
        "category_path": path[:3],
        "features": features[:20],
        "description": clean_text(" ".join(raw.get("description") or []))[:4000],
        "price_cents": price_cents,
        "images": images[:8],
        "details": json.dumps(
            {clean_text(k): clean_text(v) for k, v in details.items() if isinstance(v, str)},
            ensure_ascii=False),
        "rating_avg": float(raw.get("average_rating") or 0),
        "rating_count": int(raw["rating_number"]),
        "bought_together": raw.get("bought_together") or [],
    }


PRODUCT_SCHEMA = pa.schema([
    ("parent_asin", pa.string()), ("title", pa.string()), ("brand", pa.string()),
    ("store", pa.string()), ("category_path", pa.list_(pa.string())),
    ("features", pa.list_(pa.string())), ("description", pa.string()),
    ("price_cents", pa.int64()), ("images", pa.list_(pa.string())), ("details", pa.string()),
    ("rating_avg", pa.float64()), ("rating_count", pa.int64()),
    ("bought_together", pa.list_(pa.string())),
])
INTERACTION_SCHEMA = pa.schema([
    ("user_id", pa.string()), ("parent_asin", pa.string()), ("rating", pa.int8()),
    ("ts", pa.timestamp("ms", tz="UTC")), ("verified_purchase", pa.bool_()),
])
REVIEW_SCHEMA = pa.schema([
    ("review_id", pa.string()), ("parent_asin", pa.string()), ("user_id", pa.string()),
    ("rating", pa.int8()), ("title", pa.string()), ("content", pa.string()),
    ("helpful_votes", pa.int32()), ("verified_purchase", pa.bool_()),
    ("ts", pa.timestamp("ms", tz="UTC")),
])


def _write(rows: list[dict], schema: pa.Schema, path: Path) -> None:
    """Ghi file tạm rồi đổi tên: file tồn tại = đoạn đã xong."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), tmp, compression="zstd")
    tmp.rename(path)


# ------------------------------------------------------------ từng đoạn (chạy trong process con)

def meta_chunk(url: str, start: int, end: int, out: Path) -> dict:
    seen = 0
    branches: dict[tuple, list] = defaultdict(list)
    for line in iter_lines(url, start, end):
        seen += 1
        # Loại nhanh trước khi parse JSON: phần lớn sản phẩm không có giá hoặc không có tính năng
        if b'"price": null' in line or b'"features": []' in line:
            continue
        product = to_product(json.loads(line))
        if product is None:
            continue
        heap = branches[tuple(product["category_path"])]
        item = (product["rating_count"], product["parent_asin"], product)
        if len(heap) < PER_BRANCH_CANDIDATES:
            heapq.heappush(heap, item)
        else:
            heapq.heappushpop(heap, item)
    rows = [p for heap in branches.values() for _, _, p in heap]
    _write(rows, PRODUCT_SCHEMA, out)
    return {"read": seen, "kept": len(rows)}


_ASIN_KEY = b'"parent_asin": "'


def _review_key(review: dict) -> tuple:
    return (review["helpful_votes"], review["ts"], review["review_id"])


def reviews_chunk(url: str, start: int, end: int, out: Path, reviews_out: Path,
                  subset_file: Path, salt: str) -> dict:
    subset = {a.encode() for a in pq.read_table(subset_file, columns=["parent_asin"])
              .column(0).to_pylist()}
    seen = 0
    interactions = []
    best: dict[str, list] = defaultdict(list)
    for line in iter_lines(url, start, end):
        seen += 1
        # rfind: nội dung review nằm trước khóa parent_asin, không nhầm với chữ trong review
        at = line.rfind(_ASIN_KEY) + len(_ASIN_KEY)
        if line[at:line.find(b'"', at)] not in subset:
            continue
        raw = json.loads(line)
        asin, user = raw["parent_asin"], hash_user(salt, raw["user_id"])
        interactions.append({
            "user_id": user, "parent_asin": asin, "rating": int(raw["rating"]),
            "ts": raw["timestamp"], "verified_purchase": bool(raw["verified_purchase"]),
        })
        content = mask_contacts(clean_text(raw.get("text")))[:MAX_REVIEW_CHARS]
        if len(content) < 20:
            continue
        review = {
            "review_id": hashlib.sha256(
                f"{user}{asin}{raw['timestamp']}{raw.get('asin')}".encode()).hexdigest()[:24],
            "parent_asin": asin, "user_id": user, "rating": int(raw["rating"]),
            "title": mask_contacts(clean_text(raw.get("title")))[:300], "content": content,
            "helpful_votes": max(int(raw.get("helpful_vote") or 0), 0),
            "verified_purchase": bool(raw["verified_purchase"]), "ts": raw["timestamp"],
        }
        _push(best[asin], review, REVIEWS_PER_CHUNK)
    _write([r for heap in best.values() for _, r in heap], REVIEW_SCHEMA, reviews_out)
    _write(interactions, INTERACTION_SCHEMA, out)  # ghi sau cùng: đánh dấu đoạn đã xong
    return {"read": seen, "kept": len(interactions)}


def _push(heap: list, review: dict, limit: int) -> None:
    key = _review_key(review)
    if any(k == key for k, _ in heap):
        return
    if len(heap) < limit:
        heapq.heappush(heap, (key, review))
    else:
        heapq.heappushpop(heap, (key, review))


# ------------------------------------------------------------ chọn sản phẩm

def select_products(candidates: list[dict], size: int) -> list[dict]:
    """Phân tầng theo nhánh danh mục, trong nhánh lấy theo số đánh giá giảm dần.

    Ưu tiên = hạng trong nhánh / căn bậc hai số ứng viên của nhánh: nhánh lớn được nhiều hơn
    nhưng nhánh nhỏ vẫn có mặt, và mọi tiền tố của danh sách đều phân tầng (2.000 ⊂ 20.000).
    """
    branches: dict[tuple, list] = defaultdict(list)
    seen_asin, seen_title = set(), set()
    for p in sorted(candidates, key=lambda p: (-p["rating_count"], p["parent_asin"])):
        title = p["title"].casefold()
        if p["parent_asin"] in seen_asin or title in seen_title:
            continue
        seen_asin.add(p["parent_asin"])
        seen_title.add(title)
        branches[tuple(p["category_path"])].append(p)
    ranked = [
        (rank / math.sqrt(len(items)), -p["rating_count"], p["parent_asin"], p)
        for items in branches.values() for rank, p in enumerate(items, 1)
    ]
    ranked.sort(key=lambda t: t[:3])
    return [{**t[3], "selected_rank": i} for i, t in enumerate(ranked[:size], 1)]


def build_subset(files: list[Path], size: int, out: Path) -> None:
    """Chọn trên vài cột nhẹ trước, chỉ nạp đủ cột cho sản phẩm được chọn (hàng triệu ứng viên)."""
    light = ["parent_asin", "title", "category_path", "rating_count"]
    candidates = [r for f in files for r in pq.read_table(f, columns=light).to_pylist()]
    rank = {p["parent_asin"]: p["selected_rank"] for p in select_products(candidates, size)}
    logger.info("Chọn %d sản phẩm từ %d ứng viên", len(rank), len(candidates))
    wanted = pa.array(list(rank))
    rows: dict[str, dict] = {}
    for f in files:
        table = pq.read_table(f)
        for row in table.filter(pc.is_in(table["parent_asin"], wanted)).to_pylist():
            old = rows.get(row["parent_asin"])
            if old is None or row["rating_count"] > old["rating_count"]:
                rows[row["parent_asin"]] = {**row, "selected_rank": rank[row["parent_asin"]]}
    _write(sorted(rows.values(), key=lambda p: p["selected_rank"]),
           PRODUCT_SCHEMA.append(pa.field("selected_rank", pa.int32())), out)


def merge_reviews(files: list[Path], out: Path) -> int:
    """50 review hữu ích nhất mỗi sản phẩm: xếp hạng trên cột khóa, rồi lọc từng file."""
    keys = pa.concat_tables(
        pq.read_table(f, columns=["parent_asin", "helpful_votes", "ts", "review_id"]) for f in files
    ).sort_by([("parent_asin", "ascending"), ("helpful_votes", "descending"),
               ("ts", "descending"), ("review_id", "ascending")])
    keep: set[str] = set()
    current, count = None, 0
    for asin, review_id in zip(keys["parent_asin"].to_pylist(), keys["review_id"].to_pylist()):
        if asin != current:
            current, count = asin, 0
        if count < REVIEWS_PER_PRODUCT and review_id not in keep:
            keep.add(review_id)
            count += 1
    total = 0
    tmp = out.with_suffix(".tmp")
    with pq.ParquetWriter(tmp, REVIEW_SCHEMA, compression="zstd") as writer:
        for f in files:
            table = pq.read_table(f)
            # Một review có thể nằm ở hai file danh mục: lấy lần gặp đầu
            mask = []
            for review_id in table["review_id"].to_pylist():
                mask.append(review_id in keep)
                keep.discard(review_id)
            kept = table.filter(pa.array(mask, pa.bool_()))
            total += kept.num_rows
            writer.write_table(kept)
    tmp.rename(out)
    return total


# ------------------------------------------------------------ điều phối

def _run_chunks(pool: ProcessPoolExecutor, jobs: list[tuple], label: str) -> Counter:
    """jobs: (hàm, tham số…, file_đầu_ra ở vị trí 4). Bỏ qua đoạn đã có file đầu ra."""
    todo = [j for j in jobs if not j[4].exists()]
    logger.info("%s: %d đoạn, %d đã xong", label, len(jobs), len(jobs) - len(todo))
    total: Counter = Counter()
    futures = {pool.submit(*job): job for job in todo}
    for n, future in enumerate(as_completed(futures), 1):
        stats = future.result()
        out = futures[future][4]
        out.with_suffix(".stats.json").write_text(json.dumps(stats))
        logger.info("%s %d/%d %s %s", label, n, len(todo), out.name, stats)
    for job in jobs:
        total.update(json.loads(job[4].with_suffix(".stats.json").read_text()))
    return total


def _chunks(url: str, limit: int | None) -> list[tuple[int, int]]:
    size = file_size(url)
    ranges = [(s, min(s + CHUNK_BYTES, size)) for s in range(0, size, CHUNK_BYTES)]
    return ranges[:limit]


def _salt(out: Path) -> str:
    """AMAZON_USER_SALT, hoặc sinh một lần và giữ cạnh dữ liệu (thư mục data/ không vào git)."""
    if os.getenv("AMAZON_USER_SALT"):
        return os.environ["AMAZON_USER_SALT"]
    path = out / ".user_salt"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(16))
    return path.read_text()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--size", type=int, default=20_000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit-chunks", type=int, help="chỉ đọc N đoạn đầu mỗi file (chạy thử)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    work = out / "_work"
    salt = _salt(out)
    report: dict = {"source": "Amazon Reviews 2023", "size": args.size,
                    "limit_chunks": args.limit_chunks}

    with ProcessPoolExecutor(args.workers) as pool:
        jobs = []
        for category in CATEGORIES:
            url = f"{BASE_URL}/meta_categories/meta_{category}.jsonl"
            for start, end in _chunks(url, args.limit_chunks):
                jobs.append((meta_chunk, url, start, end,
                             work / f"meta/{category}-{start // CHUNK_BYTES:03d}.parquet"))
        report["meta"] = dict(_run_chunks(pool, jobs, "meta"))

        subset_file = out / "catalog_subset.parquet"
        if not subset_file.exists():
            build_subset([j[4] for j in jobs], args.size, subset_file)
        table = pq.read_table(subset_file, columns=["category_path"])
        report["products"] = table.num_rows
        report["branches"] = len({tuple(p) for p in table.column(0).to_pylist()})

        jobs = []
        for category in CATEGORIES:
            url = f"{BASE_URL}/review_categories/{category}.jsonl"
            for start, end in _chunks(url, args.limit_chunks):
                name = f"{category}-{start // CHUNK_BYTES:03d}.parquet"
                jobs.append((reviews_chunk, url, start, end, out / "interactions" / name,
                             work / "reviews" / name, subset_file, salt))
        report["reviews"] = dict(_run_chunks(pool, jobs, "reviews"))

    report["reviews_displayed"] = merge_reviews(
        sorted((work / "reviews").glob("*.parquet")), out / "reviews.parquet")
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    logger.info("Xong: %s", report)


if __name__ == "__main__":
    main()
