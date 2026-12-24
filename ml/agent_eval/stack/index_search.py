"""Đưa sản phẩm và tồn kho từ outbox của catalog, cart-order vào chỉ mục search. Thay cho Kafka ở stack eval."""

import os

from ecom_events import registry
from search.db import db
from search.indexer import index_product, update_stock
from sqlalchemy import create_engine, text

APPLY = {"catalog.product.upserted.v1": index_product, "inventory.stock.adjusted.v1": update_stock}

count = 0
for name in ("ORDER_DATABASE_URL", "CATALOG_DATABASE_URL"):  # tồn kho trước, để in_stock đúng ngay
    with create_engine(os.environ[name]).connect() as source, db.factory() as session, session.begin():
        for topic, payload in source.execute(text("SELECT topic, payload_avro FROM outbox WHERE topic = ANY(:t) ORDER BY id"), {"t": list(APPLY)}):
            APPLY[topic](registry.decode(topic, payload)["payload"], session)
            count += 1
print({"indexed": count})
