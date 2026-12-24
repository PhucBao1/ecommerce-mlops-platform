"""`data/catalog.yaml` → file mà các job nạp dữ liệu của service đọc được (`make eval-up` gọi).

    python -m agent_eval.fixtures
"""

import csv
import json
from datetime import datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq

from agent_eval.data import ROOT, catalog

STOCK = 100_000  # đủ cho mọi lần chạy, để lần này không làm lần sau hết hàng
OUT = ROOT / "build"


def products(data: dict) -> list[dict]:
    return [{
        "parent_asin": p["id"], "title": p["title"], "brand": p["brand"], "store": p["brand"],
        "category_path": data["categories"][p["cat"]], "features": p["features"],
        "description": " ".join(filter(None, [f"{p['title']}. {'. '.join(p['features'])}.", p.get("note")])),
        "price_cents": p["price"], "images": [], "details": json.dumps({"Brand": p["brand"]}),
        "rating_avg": float(p["rating"]), "rating_count": p["reviews"], "bought_together": [], "selected_rank": i,
    } for i, p in enumerate(data["products"], 1)]


def reviews(data: dict) -> list[dict]:
    return [{"review_id": f"{pid}-{i}", "parent_asin": pid, "user_id": f"usr_az_eval{i}", "rating": rating, "title": title,
             "content": content, "helpful_votes": 10 - i, "verified_purchase": True, "ts": datetime(2025, 6, 1 + i, tzinfo=timezone.utc)}
            for pid, rows in data["reviews"].items() for i, (rating, title, content) in enumerate(rows)]


def main() -> None:
    data = catalog()
    OUT.mkdir(exist_ok=True)
    text_list = pa.list_(pa.string())
    pq.write_table(pa.Table.from_pylist(products(data), schema=pa.schema([
        ("parent_asin", pa.string()), ("title", pa.string()), ("brand", pa.string()), ("store", pa.string()),
        ("category_path", text_list), ("features", text_list), ("description", pa.string()), ("price_cents", pa.int64()),
        ("images", text_list), ("details", pa.string()), ("rating_avg", pa.float64()), ("rating_count", pa.int64()),
        ("bought_together", text_list), ("selected_rank", pa.int32())])), OUT / "catalog.parquet")
    pq.write_table(pa.Table.from_pylist(reviews(data)), OUT / "reviews.parquet")
    with (OUT / "stock.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["variant_id", "on_hand"])
        writer.writerows([f"var_{p['id']}", p.get("stock", STOCK)] for p in data["products"])
    print({"products": len(data["products"]), "dir": str(OUT)})


if __name__ == "__main__":
    main()
