"""Service review (US-1.12, US-1.4; design doc review)."""

from datetime import datetime, timezone

import pytest
from ecom_common.testing import assert_openapi_committed
from ecom_events import registry
from ecom_events.outbox import OutboxEvent
from review.importer import run_import
from review.models import Review
from review.text import clean, language
from sqlalchemy import select


def events(database):
    with database.factory() as s:
        return [registry.decode(e.topic, e.payload_avro) for e in s.scalars(select(OutboxEvent))]


def test_us_1_12_ac1_delivered_order_gives_verified_review(client, write, database):
    r = write(rating=4, content="  Pin tốt, gọi 0912 345 678 nhé  ")
    assert r.status_code == 201, r.text
    assert r.json()["is_verified_purchase"] is True
    [shown] = client.get("/v1/products/prd_a/reviews").json()["items"]
    assert shown["content"] == "Pin tốt, gọi [số điện thoại] nhé" and shown["language"] == "vi"
    assert "user_id" not in shown and "order_id" not in shown and "u1" not in shown["display_name"]
    [event] = events(database)
    assert event["event_type"] == "review.review.submitted"
    assert event["payload"]["rating"] == 4 and "0912" not in event["payload"]["content"]


def test_us_1_12_ac2_only_what_you_bought(write, orders, database):
    assert write(product_id="prd_x").json()["code"] == "NOT_PURCHASED"
    assert write("u2").status_code == 404  # đơn của người khác
    assert write(order_id="ord_none").status_code == 404
    assert write(order_id="../../v1/orders").status_code == 404
    orders.by_id["ord_1"]["status"] = "SHIPPED"
    assert write().json()["code"] == "NOT_DELIVERED"
    assert events(database) == []


def test_completed_order_can_still_be_reviewed(write, orders):
    orders.by_id["ord_1"]["status"] = "COMPLETED"
    assert write().status_code == 201


def test_agent_cannot_write_for_user(write):
    assert write(azp="agent-buyer").status_code == 403
    assert write(azp="svc-review").status_code == 403


def test_one_review_per_product_and_order(client, write, idp, database):
    assert write().status_code == 201
    assert write().json()["code"] == "ALREADY_REVIEWED"
    assert write(product_id="prd_b").status_code == 201
    assert len(events(database)) == 2
    mine = client.get("/v1/reviews/mine?order_id=ord_1", headers=idp.headers("u1", "review")).json()["items"]
    assert {r["product_id"] for r in mine} == {"prd_a", "prd_b"}
    assert client.get("/v1/reviews/mine?order_id=ord_1", headers=idp.headers("u2", "review")).json()["items"] == []


@pytest.mark.parametrize("body", [{"rating": 0}, {"rating": 6}, {"content": "   "}, {"content": "x" * 5001}])
def test_invalid_review(write, body):
    assert write(**body).status_code == 400


def test_identity_cannot_be_sent(client, idp):
    r = client.post("/v1/reviews", headers=idp.headers("u1", "review"), json={
        "order_id": "ord_1", "product_id": "prd_a", "rating": 5, "content": "ok", "user_id": "u2"})
    assert r.status_code == 400


def test_rate_limit(write, monkeypatch, orders):
    monkeypatch.setenv("MAX_REVIEWS_PER_HOUR", "1")
    from review.settings import get_settings

    get_settings.cache_clear()
    assert write().status_code == 201
    r = write(product_id="prd_b")
    assert r.status_code == 429 and r.headers["Retry-After"]


def test_us_1_12_ac3_sentiment_only_from_nlp(client, write, idp, database):
    url = f"/v1/internal/reviews/{write().json()['id']}/sentiment"
    body = {"score": 0.9, "model": "phobert"}
    assert client.patch(url, json=body, headers=idp.headers("u1", "review")).status_code == 403
    assert client.patch(url, json=body, headers=idp.headers("x", "review", azp="svc-storefront")).status_code == 403
    nlp = idp.headers("x", "review", azp="svc-nlp")
    assert client.patch(url, json=body, headers=nlp).status_code == 204
    assert client.patch(url, json={"score": 2, "model": "m"}, headers=nlp).status_code == 400
    assert client.patch(url.replace("rev_", "rev_x"), json=body, headers=nlp).status_code == 404
    with database.factory() as s:
        assert s.scalar(select(Review.sentiment_score)) == 0.9


def amazon(i, *, rating=5, votes=0, verified=True, day=1, content="Great sound"):
    return {"review_id": f"r{i}", "parent_asin": "A", "user_id": f"usr_az_{i}", "rating": rating, "title": "t",
            "content": content, "helpful_votes": votes, "verified_purchase": verified,
            "ts": datetime(2022, 1, day, tzinfo=timezone.utc)}


@pytest.fixture
def load(client, tmp_path):
    def _load(rows):
        import pyarrow as pa
        import pyarrow.parquet as pq

        pq.write_table(pa.Table.from_pylist(rows), tmp_path / "r.parquet")
        return run_import(tmp_path / "r.parquet")
    return _load


def test_us_1_4_list_filter_sort_page(client, load, database):
    rows = [amazon(i, rating=1 + i % 5, votes=i % 3, verified=i % 2 == 0, day=1 + i) for i in range(12)]
    assert load(rows) == {"read": 12, "added": 12, "existing": 0}
    assert load(rows)["added"] == 0  # chạy lại không nhân đôi
    assert events(database) == []
    url = "/v1/products/prd_a/reviews"
    for sort, key in (("helpful", lambda r: (r["helpful_votes"], r["created_at"])), ("newest", lambda r: r["created_at"])):
        seen, token = [], None
        while True:
            page = client.get(url, params={"sort": sort, "page_size": 5, **({"page_token": token} if token else {})}).json()
            seen += page["items"]
            if not (token := page["next_page_token"]):
                break
        assert len({r["id"] for r in seen}) == 12 and seen == sorted(seen, key=key, reverse=True)
    assert all(r["rating"] == 3 for r in client.get(url, params={"rating": 3}).json()["items"])
    assert len(client.get(url, params={"verified": True, "page_size": 50}).json()["items"]) == 6
    assert client.get(url, params={"page_token": "abc"}).status_code == 400
    summary = client.get(f"{url}/summary").json()
    assert summary["review_count"] == 12 and summary["stars"] == [3, 3, 2, 2, 2]
    assert client.get("/v1/products/prd_none/reviews/summary").json()["rating_avg"] is None


@pytest.mark.parametrize("text, expected", [
    ("Hàng đẹp, giao nhanh", "vi"), ("hang dep giao nhanh lam", "vi"), ("Great sound for the price", "en"),
    ("Long battery, ok shop", "en"), ("👍", "en")])
def test_language(text, expected):
    assert language(text) == expected


def test_clean_masks_contacts():
    text = clean("Liên hệ +84 912.345.678, a.b@c.vn hoặc https://x.vn/a?b\x00 giá 1200000 đồng")
    assert text == "Liên hệ [số điện thoại], [email] hoặc [link] giá 1200000 đồng"


def test_openapi_is_committed(client):
    assert_openapi_committed(client.app, "review")
