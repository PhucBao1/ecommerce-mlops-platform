"""Người bán quản lý sản phẩm của mình (US-3.1, US-3.6)."""

import uuid

import pytest
from catalog.importer import category_ids, seller_id
from catalog.models import PriceHistory
from conftest import row
from ecom_events import registry
from ecom_events.outbox import OutboxEvent
from sqlalchemy import select

ME = seller_id("Acme Store")
LEAF = category_ids(["Electronics", "Audio", "Headphones"])[-1]
PRODUCT = "/v1/seller/products/prd_b001"
NEW = {"title": "Acme Mini", "category_id": LEAF, "price_cents": 1999, "features": ["USB-C"],
       "attributes": [{"key": "Color", "value": "Red"}], "images": ["https://m.media-amazon.com/images/I/a.jpg"]}


@pytest.fixture
def seller(client, load, idp):
    """Gọi API như chủ shop "Acme Store" (hoặc shop khác qua `as_`)."""
    load([row(1), row(2), row(3, store="Other Store")])

    def _call(method, path, body=None, as_=ME, **claims):
        headers = idp.headers("user-1", "catalog", **{"azp": "seller", "roles": ("seller",), "seller_id": as_, **claims})
        return client.request(method, path, json=body, headers={**headers, "Idempotency-Key": str(uuid.uuid4())})

    return _call


@pytest.fixture
def price(seller):
    def _price(cents, revision=None, **kw):
        revision = revision or seller("GET", PRODUCT).json()["revision"]
        return seller("PATCH", "/v1/seller/variants/var_b001/price", {"price_cents": cents, "revision": revision}, **kw)

    return _price


def changes(seller):
    return seller("GET", "/v1/seller/changes").json()["items"]


def undo(seller, change, **kw):
    return seller("POST", f"/v1/seller/changes/{change['id']}:undo", **kw)


def last_event(database):
    with database.factory() as s:
        event = s.scalars(select(OutboxEvent).order_by(OutboxEvent.created_at.desc(), OutboxEvent.id.desc())).first()
        return registry.decode(event.topic, event.payload_avro)


def test_us_3_1_draft_is_invisible_until_published(seller, client, database):
    draft = seller("POST", "/v1/seller/products", NEW)
    assert draft.status_code == 201
    draft = draft.json()
    assert draft["status"] == "DRAFT" and draft["attributes"] == [{"key": "Color", "value": "Red", "source": "seller"}]
    assert last_event(database)["payload"]["status"] == "DRAFT"
    assert client.get(f"/v1/products/{draft['id']}").status_code == 404
    assert client.get(f"/v1/variants?ids={draft['default_variant_id']}").json()["items"] == []
    done = seller("POST", f"/v1/seller/products/{draft['id']}:publish", {"revision": draft["revision"]}).json()
    assert done["status"] == "ACTIVE"
    public = client.get(f"/v1/products/{draft['id']}").json()
    assert public["released_on"] and public["seller"]["id"] == ME
    assert last_event(database)["payload"]["status"] == "ACTIVE"


def test_create_is_idempotent(client, seller, idp):
    headers = {**idp.headers("user-1", "catalog", azp="seller", roles=("seller",), seller_id=ME),
               "Idempotency-Key": str(uuid.uuid4())}
    first, again = (client.post("/v1/seller/products", json=NEW, headers=headers) for _ in range(2))
    assert first.json() == again.json()
    assert len(seller("GET", "/v1/seller/products").json()["items"]) == 3


@pytest.mark.parametrize("bad", [
    {"images": ["https://tracker.example/p.gif"]}, {"images": ["http://m.media-amazon.com/a.jpg"]},
    {"images": ["https://m.media-amazon.com.evil.test/a.jpg"]}, {"category_id": "cat_none"},
    {"price_cents": 0}, {"title": "  "}, {"seller_id": "sel_other"}, {"status": "ACTIVE"}])
def test_create_rejects_bad_input(seller, bad):
    assert seller("POST", "/v1/seller/products", {**NEW, **bad}).status_code == 400


def test_update_changes_only_sent_fields_and_the_public_page(seller, client):
    assert client.get("/v1/products/prd_b001").json()["title"] == "Acme Headphones 1"  # đã vào cache
    before = seller("GET", PRODUCT).json()
    after = seller("PATCH", PRODUCT, {"revision": before["revision"], "title": "Better title", "attributes": [
        {"key": "Color", "value": "Black"}, {"key": "Weight", "value": "200 g"}]}).json()
    assert (after["title"], after["features"], after["revision"]) == ("Better title", before["features"], before["revision"] + 1)
    assert [a["source"] for a in after["attributes"]] == ["dataset", "seller"]
    assert client.get("/v1/products/prd_b001").json()["title"] == "Better title"
    [change] = changes(seller)
    assert change["action"] == "update" and change["before"]["title"] == "Acme Headphones 1"


def test_stale_form_does_not_overwrite(seller, database):
    revision = seller("GET", PRODUCT).json()["revision"]
    assert seller("PATCH", PRODUCT, {"revision": revision, "title": "A"}).status_code == 200
    assert seller("PATCH", PRODUCT, {"revision": revision, "title": "B"}).json()["code"] == "REVISION_CONFLICT"
    # Không đổi gì thì không sinh nhật ký
    assert seller("PATCH", PRODUCT, {"revision": revision + 1, "title": "A"}).json()["revision"] == revision + 1
    assert len(changes(seller)) == 1


def test_reimport_keeps_what_the_seller_wrote(seller, load, client):
    seller("PATCH", PRODUCT, {"revision": 1, "title": "Mine"})
    load([row(1, title="From Amazon again")])
    assert client.get("/v1/products/prd_b001").json()["title"] == "Mine"


def test_archive_hides_and_undo_brings_back(seller, client):
    hidden = seller("POST", f"{PRODUCT}:archive", {"revision": 1}).json()
    assert hidden["status"] == "HIDDEN" and client.get("/v1/products/prd_b001").status_code == 404
    assert undo(seller, changes(seller)[0]).json()["status"] == "ACTIVE"
    assert client.get("/v1/products/prd_b001").status_code == 200


@pytest.mark.parametrize("cents,ok", [(500, True), (1500, True), (499, False), (1501, False)])
def test_us_3_6_ac1_price_moves_at_most_half_each_time(price, seller, cents, ok):
    response = price(cents)
    assert response.status_code == (200 if ok else 409)
    if not ok:
        assert response.json()["code"] == "PRICE_CHANGE_TOO_LARGE"
        assert (response.json()["errors"][0]["min"], response.json()["errors"][0]["max"]) == (500, 1500)
        assert changes(seller) == []


def test_us_3_6_ac2_undo_restores_the_price_and_leaves_a_trace(price, seller, client, database):
    price(500)
    [change] = changes(seller)
    assert undo(seller, change).json()["price_cents"] == 1000  # +100%, vẫn cho vì là giá cũ
    assert client.get("/v1/variants/var_b001/price").json()["price_cents"] == 1000
    latest, first = changes(seller)
    assert latest["action"] == "undo" and first["undone"] and not first["can_undo"]
    assert undo(seller, change).json()["code"] == "ALREADY_UNDONE"
    assert last_event(database)["payload"]["price_cents"] == 1000
    with database.factory() as s:
        history = s.scalars(select(PriceHistory.price_cents).where(PriceHistory.variant_id == "var_b001")
                            .order_by(PriceHistory.id)).all()
    assert history == [1000, 500, 1000]


def test_undo_does_not_erase_a_newer_change(price, seller):
    price(900)
    price(800)
    newer, older = changes(seller)
    assert undo(seller, older).json()["code"] == "CHANGED_SINCE"
    assert undo(seller, newer).json()["price_cents"] == 900
    assert undo(seller, older).json()["price_cents"] == 1000


def test_first_publish_cannot_be_undone(seller):
    draft = seller("POST", "/v1/seller/products", NEW).json()
    seller("POST", f"/v1/seller/products/{draft['id']}:publish", {"revision": draft["revision"]})
    for change in changes(seller):
        assert not change["can_undo"] and undo(seller, change).json()["code"] == "NOT_UNDOABLE"


def test_other_shop_sees_and_changes_nothing(seller, price):
    price(900)
    [change] = changes(seller)
    other = {"as_": seller_id("Other Store")}
    assert [p["id"] for p in seller("GET", "/v1/seller/products", **other).json()["items"]] == ["prd_b003"]
    assert seller("GET", "/v1/seller/changes", **other).json()["items"] == []
    for method, path, body in (("GET", PRODUCT, None), ("PATCH", PRODUCT, {"revision": 2, "title": "x"}),
                               ("POST", f"{PRODUCT}:archive", {"revision": 2}), ("POST", f"{PRODUCT}:publish", {"revision": 2}),
                               ("PATCH", "/v1/seller/variants/var_b001/price", {"revision": 2, "price_cents": 901}),
                               ("POST", f"/v1/seller/changes/{change['id']}:undo", None)):
        assert seller(method, path, body, **other).status_code == 404, path


def test_buyer_and_agent_without_scope_are_refused(seller, price):
    for claims in ({"roles": ("buyer",)}, {"as_": None}, {"azp": "agent-seller", "scope": "seller:catalog:write"}):
        assert price(900, revision=1, **claims).status_code == 403
    agent = {"azp": "agent-seller", "scope": "seller:price:write"}
    assert price(900, revision=1, **agent).status_code == 200
    [change] = changes(seller)
    assert change["actor"] == {"type": "agent"}
    assert undo(seller, change, **agent).status_code == 403


def test_list_searches_filters_and_pages(seller):
    page = seller("GET", "/v1/seller/products?page_size=1").json()
    rest = seller("GET", f"/v1/seller/products?page_size=1&page_token={page['next_page_token']}").json()
    assert {page["items"][0]["id"], rest["items"][0]["id"]} == {"prd_b001", "prd_b002"} and rest["next_page_token"] is None
    assert [p["id"] for p in seller("GET", "/v1/seller/products?q=phones 2").json()["items"]] == ["prd_b002"]
    assert seller("GET", "/v1/seller/products?q=%25").json()["items"] == []
    assert seller("GET", "/v1/seller/products?status=HIDDEN").json()["items"] == []


def test_variant_owner_is_internal(client, seller, idp):
    url = "/v1/internal/variants?ids=var_b001,var_b003,var_x"
    assert seller("GET", url).status_code == 403
    items = client.get(url, headers=idp.headers("svc", "catalog", azp="svc-cart-order")).json()["items"]
    assert {i["variant_id"]: i["seller_id"] for i in items} == {"var_b001": ME, "var_b003": seller_id("Other Store")}


def test_long_dataset_content_can_be_saved_back(seller, load, client):
    load([row(4, features=["x" * 1400], details='{"Notes": "%s"}' % ("y" * 3600))])
    product = seller("GET", "/v1/seller/products/prd_b004").json()
    body = {k: product[k] for k in ("title", "features", "revision", "description")} | {
        "attributes": [{"key": a["key"], "value": a["value"]} for a in product["attributes"]]}
    assert seller("PATCH", "/v1/seller/products/prd_b004", body).json()["revision"] == product["revision"]  # không đổi gì


# ------------------------------------------------------------------ enrichment ghi thuộc tính (US-3.3)

@pytest.fixture
def enrich(client, seller, idp):
    def _enrich(product_id="prd_b001", azp="svc-enrichment", **values):
        body = {"attributes": [{"key": k.replace("_", " "), "value": v, "confidence": 0.95} for k, v in values.items()]}
        return client.post(f"/v1/internal/products/{product_id}/attributes", json=body,
                           headers=idp.headers("svc", "catalog", azp=azp, roles=()))
    return _enrich


def test_us_3_3_enrichment_only_adds_missing_keys(enrich, seller, database):
    assert enrich(Material="Plastic", color="Red").json() == {"written": ["Material"]}
    assert enrich(Material="Plastic").json() == {"written": []}
    attributes = {a["key"]: (a["value"], a["source"]) for a in seller("GET", PRODUCT).json()["attributes"]}
    assert attributes["Color"] == ("Black", "dataset") and attributes["Material"] == ("Plastic", "enrichment")
    event = last_event(database)
    assert event["actor"]["type"] == "system" and event["payload"]["attributes"]["Material"] == "Plastic"
    assert event["payload"]["description"] == "Nice" and event["payload"]["seller_id"] == ME


def test_us_3_3_seller_can_undo_enrichment_and_it_stays_away(enrich, seller):
    enrich(Material="Plastic")
    change = changes(seller)[0]
    assert change["actor"] == {"type": "system"} and change["can_undo"]
    assert undo(seller, change).status_code == 200
    assert enrich(Material="Plastic").json() == {"written": []}  # người bán đã đụng vào: máy không ghi nữa


def test_only_enrichment_may_write_attributes(enrich):
    assert enrich(azp="svc-review", Material="Plastic").status_code == 403
    assert enrich(product_id="prd_none", Material="Plastic").status_code == 404


def test_republish_keeps_versions(client, load, database):
    from catalog.republish import republish

    load([row(1), row(2)])
    assert republish() == 2
    assert last_event(database)["payload"]["version"] == 1
