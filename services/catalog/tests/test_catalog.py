"""Service catalog (US-1.4, US-1.14; design doc catalog)."""

import csv

from conftest import row
from ecom_events import registry
from ecom_events.outbox import OutboxEvent
from sqlalchemy import select


def events(database):
    with database.factory() as s:
        return [registry.decode(e.topic, e.payload_avro) for e in s.scalars(select(OutboxEvent).order_by(OutboxEvent.id))]


def test_us_1_4_product_detail(client, load):
    load([row(1, price=1299)])
    body = client.get("/v1/products/prd_b001").json()
    assert body["price_cents"] == 1299 and body["currency"] == "USD"
    assert body["default_variant_id"] == body["variants"][0]["id"] == "var_b001"
    assert [c["name"] for c in body["category_path"]] == ["Electronics", "Audio", "Headphones"]
    assert body["category_path"][0]["name_vi"] == "Điện tử"
    assert body["seller"]["name"] == "Acme Store"
    assert {a["key"]: a["value"] for a in body["attributes"]}["Color"] == "Black"
    assert body["released_on"] == "2015-06-03"
    assert client.get("/v1/products/prd_none").status_code == 404


def test_import_is_idempotent_and_bumps_version_only_on_change(client, load, database, cache):
    assert load([row(1), row(2)]) == {"read": 2, "changed": 2, "unchanged": 0}
    assert load([row(1), row(2)]) == {"read": 2, "changed": 0, "unchanged": 2}
    assert len(events(database)) == 2
    client.get("/v1/products/prd_b001")
    assert load([row(1, price=900), row(2)])["changed"] == 1
    assert client.get("/v1/products/prd_b001").json()["price_cents"] == 900  # cache đã bị xóa
    last = events(database)[-1]
    assert last["payload"]["version"] == 2 and last["payload"]["price_cents"] == 900


def test_event_is_a_full_snapshot(client, load, database):
    load([row(1)])
    [event] = events(database)
    assert event["event_type"] == "catalog.product.upserted" and event["actor"]["type"] == "system"
    p = event["payload"]
    assert p["category_path"] == ["Electronics", "Audio", "Headphones"] and len(p["category_ids"]) == 3
    assert p["features"] and p["attributes"]["Color"] == "Black" and p["thumbnail_url"].endswith("1-0.jpg")


def test_reimport_keeps_rating_owned_by_reviews(client, load, database):
    load([row(1)])
    from catalog.models import Product
    with database.factory() as s, s.begin():
        s.get(Product, "prd_b001").rating_count = 101
    load([row(1, price=5, ratings=999)])
    assert client.get("/v1/products/prd_b001").json()["rating_count"] == 101


def test_batch_keeps_order_and_skips_unknown(client, load):
    load([row(1), row(2)])
    items = client.get("/v1/products", params={"ids": "prd_b002,nope,prd_b001"}).json()["items"]
    assert [i["id"] for i in items] == ["prd_b002", "prd_b001"]
    assert client.get("/v1/products", params={"ids": ",".join(map(str, range(101)))}).status_code == 400


def test_category_listing_pages_through_descendants_in_every_order(client, load):
    load([row(i, price=100 * (i % 3 + 1), ratings=i % 4) for i in range(1, 8)]
         + [row(9, path=("Home & Kitchen", "Bath"))])
    tree = client.get("/v1/categories").json()["items"]
    root = next(c for c in tree if c["name"] == "Electronics")
    assert root["product_count"] == 7
    for sort, key in {"popular": lambda i: -i["rating_count"], "price_asc": lambda i: i["price_cents"],
                      "price_desc": lambda i: -i["price_cents"], "newest": lambda i: 0}.items():
        seen, token = [], None
        while True:
            r = client.get(f"/v1/categories/{root['id']}/products",
                           params={"sort": sort, "page_size": 3, **({"page_token": token} if token else {})})
            seen += r.json()["items"]
            token = r.json()["next_page_token"]
            if not token:
                break
        assert len({i["id"] for i in seen}) == len(seen) == 7, sort
        assert [key(i) for i in seen] == sorted(key(i) for i in seen), sort


def test_page_token_from_another_sort_is_rejected(client, load):
    load([row(1), row(2)])
    root = client.get("/v1/categories").json()["items"][0]["id"]
    token = client.get(f"/v1/categories/{root}/products", params={"page_size": 1}).json()["next_page_token"]
    r = client.get(f"/v1/categories/{root}/products", params={"sort": "newest", "page_token": token})
    assert r.status_code == 400 and r.json()["code"] == "INVALID_PAGE_TOKEN"


def test_variant_price_for_checkout(client, load):
    load([row(1, price=1234)])
    assert client.get("/v1/variants/var_b001/price").json()["price_cents"] == 1234
    [item] = client.get("/v1/variants", params={"ids": "var_b001,var_x"}).json()["items"]
    assert item["product_id"] == "prd_b001" and item["title"] and item["thumbnail_url"]


def test_initial_stock_covers_out_of_stock_and_low_stock(load, tmp_path):
    out = tmp_path / "stock.csv"
    load([row(i) for i in range(1, 301)], stock_out=out, max_rank=250)
    rows = list(csv.DictReader(out.open()))
    counts = [int(r["on_hand"]) for r in rows]
    assert len(rows) == 250 and counts.count(0) > 0 and any(1 <= c <= 5 for c in counts)


def test_redis_down_still_serves(client, load, monkeypatch):
    import redis

    class Down:
        def __getattr__(self, name):
            def fail(*a, **k):
                raise redis.ConnectionError
            return fail

    load([row(1)])
    monkeypatch.setattr("catalog.cache._client", lambda: Down())
    assert client.get("/v1/products/prd_b001").status_code == 200


def test_health_ready(client):
    assert client.get("/ready").status_code == 200


def test_openapi_is_committed(client):
    from ecom_common.testing import assert_openapi_committed

    assert_openapi_committed(client.app, "catalog")


def submit_review(database, rating, event_id, product_id="prd_b001"):
    """Đưa event qua đúng consumer idempotent của ecom_events."""
    from types import SimpleNamespace

    from catalog import ratings  # noqa: F401
    from ecom_events.consumer import HANDLERS, EventProcessor
    from ecom_events.envelope import Actor, build_envelope

    envelope = build_envelope("review.review.submitted.v1", {
        "review_id": "rev_1", "product_id": product_id, "order_id": "ord_1", "rating": rating, "content": "ok",
        "language": "en", "is_verified_purchase": True,
    }, producer="review", actor=Actor(type="user", id="u1"), user_id="u1", event_id=event_id)
    [handler] = [h for h in HANDLERS if h.topic == "review.review.submitted.v1"]
    return EventProcessor(handler, SimpleNamespace(decode=lambda *_: envelope), None,
                          session_factory=database.factory, backoff=()).process("t", None, b"")


def test_us_1_12_ac1_new_review_updates_rating_once(client, load, database):
    load([row(1, ratings=100)])  # 4,4 sao
    assert client.get("/v1/products/prd_b001").json()["rating_count"] == 100  # vào cache
    assert submit_review(database, 1, "e1") == "processed"
    assert submit_review(database, 1, "e1") == "duplicate"
    body = client.get("/v1/products/prd_b001").json()
    assert (body["rating_avg"], body["rating_count"], body["version"]) == (4.37, 101, 2)
    last = events(database)[-1]["payload"]
    assert last["rating_count"] == 101 and last["category_path"] == ["Electronics", "Audio", "Headphones"]
    assert submit_review(database, 5, "e2", "prd_none") == "processed"


def test_small_rating_changes_add_up(client, load, database):
    load([row(1, ratings=10_000)])
    for i in range(30):
        submit_review(database, 1, f"e{i}")
    assert client.get("/v1/products/prd_b001").json()["rating_avg"] == 4.39
