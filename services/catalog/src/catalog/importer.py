"""Job `catalog-import`: tập con Amazon → catalog_db (design doc 4.2). Chạy lại được.

    python -m catalog.importer --subset data/dev/catalog_subset.parquet --max-rank 2000 \\
        --stock-out data/dev/initial_stock.csv

Sản phẩm không đổi nội dung thì bỏ qua (không tăng version, không phát event). Tồn kho ban đầu
là **mô phỏng**, ghi ra CSV cho cart-order nạp: catalog không giữ tồn kho.
"""

import argparse
import csv
import hashlib
import json
import logging
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq
import yaml
from ecom_common.logging import setup_json_logging
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from catalog import cache
from catalog.db import db
from catalog.events import product_upserted
from catalog.models import Category, PriceHistory, Product, ProductAttribute, ProductImage, Seller, Variant
from catalog.settings import get_settings

logger = logging.getLogger(__name__)
BATCH = 200
MAX_ATTRIBUTES = 30


def _digest(*parts: str, length: int = 12) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:length]


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "khac"


def category_ids(path: list[str]) -> list[str]:
    """ID theo cả đường dẫn: "Accessories" ở hai nhánh là hai danh mục khác nhau."""
    return [f"cat_{_digest(*path[:i + 1], length=10)}" for i in range(len(path))]


def released_on(details: dict) -> date | None:
    try:
        return datetime.strptime(details.get("Date First Available", ""), "%B %d, %Y").date()
    except ValueError:
        return None


def initial_stock(source_id: str, rating_count: int) -> int:
    """Tồn kho mô phỏng, cố định theo sản phẩm: 3% hết hàng, 7% sắp hết (1–5), còn lại theo độ phổ biến."""
    h = int(_digest("stock", source_id, length=8), 16)
    bucket, spread = h % 100, (h // 100) % 50
    if bucket < 3:
        return 0
    if bucket < 10:
        return 1 + spread % 5
    return 10 + spread + min(rating_count // 200, 200)


def upsert_categories(session: Session, paths: set[tuple[str, ...]], labels: dict[str, str]) -> None:
    rows: dict[str, dict] = {}
    for path in paths:
        ids = category_ids(list(path))
        for i, category_id in enumerate(ids):
            rows[category_id] = {
                "id": category_id, "parent_id": ids[i - 1] if i else None, "name": path[i],
                "name_vi": labels.get(path[i]), "slug": slugify(path[i]),
                "path": "/".join(ids[:i + 1]), "level": i,
            }
    ordered = sorted(rows.values(), key=lambda r: r["level"])  # cha trước con (khóa ngoại)
    for i in range(0, len(ordered), 500):
        stmt = insert(Category).values(ordered[i:i + 500])
        session.execute(stmt.on_conflict_do_update(
            index_elements=["id"], set_={"name_vi": stmt.excluded.name_vi, "slug": stmt.excluded.slug}))


def upsert_sellers(session: Session, names: set[str]) -> None:
    rows = [{"id": seller_id(n), "name": n} for n in sorted(names)]
    for i in range(0, len(rows), 500):
        session.execute(insert(Seller).values(rows[i:i + 500]).on_conflict_do_nothing())


def seller_id(name: str) -> str:
    return f"sel_{_digest(name)}"


def upsert_batch(session: Session, rows: list[dict]) -> list[str]:
    """Trả ID các sản phẩm thực sự thay đổi."""
    existing = {p.source_id: p for p in session.scalars(
        select(Product).where(Product.source_id.in_([r["parent_asin"] for r in rows]))
        .options(selectinload(Product.variants), selectinload(Product.attributes),
                 selectinload(Product.images)))}
    changed: list[tuple[Product, list[str]]] = []
    new_prices: list[Product] = []
    for row in rows:
        source = row["parent_asin"]
        details = json.loads(row["details"])
        content = {k: v for k, v in row.items() if k not in ("selected_rank", "rating_avg", "rating_count")}
        content_hash = _digest(json.dumps(content, sort_keys=True, default=str), length=64)
        product = existing.get(source)
        if product is not None and product.content_hash in (content_hash, "seller"):  # người bán đã sửa thì giữ bản của họ
            continue
        old_price = product.default_variant.price_cents if product else None
        if product is None:
            # Điểm sao chỉ lấy từ Amazon lần đầu; sau đó do review service cập nhật (4.5)
            product = Product(id=f"prd_{source.lower()}", source_id=source, version=0, status="ACTIVE",
                              rating_avg=row["rating_avg"], rating_count=row["rating_count"],
                              rating_sum=Decimal(str(row["rating_avg"])) * row["rating_count"])
            product.variants = [Variant(id=f"var_{source.lower()}", sku=source, is_default=True,
                                        options={}, price_cents=row["price_cents"])]
            session.add(product)
        else:
            product.default_variant.price_cents = row["price_cents"]
            product.attributes.clear()
            product.images.clear()
            session.flush()  # xóa dòng cũ trước khi chèn cùng khóa
            product.updated_at = func.now()
            product.revision += 1
        product.seller_id = seller_id(row["store"]) if row["store"] else None
        product.category_id = category_ids(row["category_path"])[-1]
        product.brand = row["brand"]
        product.title = row["title"]
        product.features = row["features"]
        product.description = row["description"]
        product.released_on = released_on(details)
        product.content_hash = content_hash
        product.version += 1
        pairs = [(k[:200], v) for k, v in details.items() if k and v][:MAX_ATTRIBUTES]
        product.attributes = [ProductAttribute(key=k, value=v, source="dataset", position=i)
                              for i, (k, v) in enumerate(dict(pairs).items())]
        product.images = [ProductImage(position=i, url=u) for i, u in enumerate(row["images"])]
        changed.append((product, row["category_path"]))
        if old_price != row["price_cents"]:
            new_prices.append(product)
    session.flush()
    session.add_all(PriceHistory(variant_id=p.default_variant.id, price_cents=p.default_variant.price_cents) for p in new_prices)
    for product, path in changed:
        product_upserted(session, product, path)
    return [p.id for p, _ in changed]


def run_import(subset: Path, max_rank: int | None, stock_out: Path | None) -> dict:
    table = pq.read_table(subset)
    if max_rank:
        table = table.filter(pc.less_equal(table["selected_rank"], max_rank))
    rows = table.to_pylist()
    labels_file = Path(get_settings().category_labels_file)
    labels = yaml.safe_load(labels_file.read_text(encoding="utf-8")) if labels_file.exists() else {}
    with db.factory() as session, session.begin():
        upsert_categories(session, {tuple(r["category_path"]) for r in rows}, labels or {})
        upsert_sellers(session, {r["store"] for r in rows if r["store"]})
    changed: list[str] = []
    for i in range(0, len(rows), BATCH):
        with db.factory() as session, session.begin():
            ids = upsert_batch(session, rows[i:i + BATCH])
        cache.drop(ids) if ids else None
        changed += ids
    if stock_out:
        stock_out.parent.mkdir(parents=True, exist_ok=True)
        with stock_out.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["variant_id", "on_hand"])
            writer.writerows([f"var_{r['parent_asin'].lower()}",
                              initial_stock(r["parent_asin"], r["rating_count"])] for r in rows)
    result = {"read": len(rows), "changed": len(changed), "unchanged": len(rows) - len(changed)}
    logger.info("catalog_import_done", extra=result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subset", type=Path, required=True)
    parser.add_argument("--max-rank", type=int, help="chỉ nạp selected_rank <= N")
    parser.add_argument("--stock-out", type=Path)
    args = parser.parse_args()
    setup_json_logging()
    print(run_import(args.subset, args.max_rank, args.stock_out))


if __name__ == "__main__":
    main()
