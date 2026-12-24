"""US-1.14 AC2: simulator gọi đúng API thật, mọi ID mang tiền tố `sim-`."""

import json
import random
import threading
from pathlib import Path

import httpx
import pytest
from simulator.__main__ import Runner
from simulator.behavior import load_terms, make_query, pick_click
from simulator.shop import Settings, Shop

ROOT = Path(__file__).resolve().parents[3]
PRODUCT = {"id": "prd_a", "title": "Acme Wireless Headphones with Mic", "brand": "Acme", "category_id": "cat_1",
           "default_variant_id": "var_a", "price_cents": 1000}


def test_query_uses_vietnamese_shoppers_words():
    terms = load_terms(ROOT / "configs/search/vi_en_terms.yaml")
    queries = {make_query(random.Random(i), PRODUCT["title"], "Acme", terms) for i in range(30)}
    assert any("tai nghe" in q for q in queries) and all(0 < len(q) <= 200 for q in queries)
    assert make_query(random.Random(1), "Zyx Flurble Gadgetron Deluxe", None, {}) == "flurble gadgetron deluxe"


def test_better_ranking_gets_more_clicks():
    good = [("x", "cat_1")] * 5 + [("y", "cat_2")] * 5
    rng = random.Random(0)
    clicks = {name: sum(pick_click(rng, r, ("t", "cat_1")) is not None for _ in range(2000))
              for name, r in (("good", good), ("bad", good[::-1]), ("none", []))}
    assert clicks["good"] > clicks["bad"] > clicks["none"] == 0


@pytest.fixture
def world():
    calls = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        path = request.url.path
        if path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        if path == "/v1/track":
            return httpx.Response(202, json={"accepted": 1, "rejected": []})
        if path == "/v1/products":
            return httpx.Response(200, json={"items": [PRODUCT]})
        if path == "/v1/search":
            return httpx.Response(200, json={"search_request_id": "r", "ranker_version": "hybrid-v1", "total": 1, "items": [{"id": "prd_a"}]})
        if path == "/v1/recommendations":
            return httpx.Response(200, json={"recommendation_id": "rec", "slot": "home.for_you", "model_version": "m",
                                             "items": [{"product_id": "prd_a"}]})
        if path == "/v1/checkout":
            return httpx.Response(201, json={"order_id": "o", "status": "AWAITING_PAYMENT", "payment_redirect_url": "http://pay.localhost/pay/p1"})
        if path.startswith("/v1/carts"):
            return httpx.Response(200, json={"items": [{"variant_id": "var_a", "quantity": 1, "available": 5}], "item_count": 1, "total_cents": 1000})
        return httpx.Response(303)

    shop = Shop(Settings(), transport=httpx.MockTransport(handle))
    return Runner(shop, {"headphones": ["tai nghe"]}, max_wait=0, users=10, stop=threading.Event()), calls


def test_replay_goes_through_real_checkout(world):
    runner, calls = world
    session = {"visitor": "usr_rs_1", "steps": [["view", "prd_a", 0], ["cart", "prd_a", 5], ["purchase", "prd_a", 9]]}
    for seed in range(20):
        runner.run(session, seed, "replay")
    assert runner.stats["orders"] == 20 and not runner.stats["failed"]
    [checkout, *_] = [c for c in calls if c.url.path == "/v1/checkout"]
    assert checkout.headers["Idempotency-Key"] and checkout.headers["Authorization"] == "Bearer t"
    assert any(c.url.path == "/pay/p1" for c in calls)  # trả qua cổng giả lập
    for c in calls:
        if c.url.path == "/v1/track":
            assert json.loads(c.content)["session_id"].startswith("sim-") and c.headers["X-Visitor-Id"] == "sim-usr_rs_1"


def test_browsing_session_stays_anonymous(world):
    runner, calls = world
    runner.run({"visitor": "v", "steps": [["view", "prd_a", 0]]}, 1, "replay")
    runner.run({"visitor": "v", "steps": [["view", "prd_a", 0]]}, 1, "search")
    assert calls and not any("Authorization" in c.headers for c in calls)


def test_payloads_match_event_schemas(world):
    import re

    runner, calls = world
    for seed in range(20):
        runner.run({"visitor": "v", "steps": [["view", "prd_a", 0], ["purchase", "prd_a", 1]]}, seed, "replay")
    seen = {}
    for c in calls:
        if c.url.path == "/v1/track":
            seen.update({e["event"]: set(e["properties"]) for e in json.loads(c.content)["events"]})
    assert len(seen) >= 7
    for event, fields in seen.items():
        name = re.sub(r"^track\.", "", event)
        schema = json.loads((ROOT / f"packages/ecom_events/src/ecom_events/schemas/track/{name}.avsc").read_text())
        assert fields == {f["name"] for f in schema["fields"]}, event
