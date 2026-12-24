"""API tìm kiếm và chỉ mục (US-1.1, US-1.2, US-1.3; design doc search)."""

import pytest
from conftest import product
from ecom_common.testing import assert_openapi_committed

HEADPHONES = product(1, "Sony Wireless Noise Cancelling Headphones", price=9900, brand="Sony")
CHEAP = product(2, "Budget Wired Headphones", price=1500)
IPHONE = product(3, "Apple iPhone 15 Pro Max 256GB Black", price=99900, brand="Apple", path=("Cell Phones", "Phones"))
IPHONE_OLD = product(4, "Apple iPhone 12 64GB", price=29900, brand="Apple", path=("Cell Phones", "Phones"))
PAN = product(5, "Cast Iron Skillet 12 inch", price=2500, path=("Home & Kitchen", "Cookware"))


def ids(response):
    assert response.status_code == 200, response.text
    return [i["id"] for i in response.json()["items"]]


def find(client, q, **params):
    return client.get("/v1/search", params={"q": q, **params})


def test_us_1_1_vietnamese_with_and_without_diacritics(client, index):
    index(HEADPHONES, CHEAP, PAN)
    a, b = ids(find(client, "tai nghe chống ồn")), ids(find(client, "tai nghe chong on"))
    assert a == b and a[0] == "prd_1"
    assert ids(find(client, "noise cancelling headphones"))[0] == "prd_1"


def test_us_1_1_ac3_exact_model_on_top(client, index):
    index(IPHONE_OLD, IPHONE, HEADPHONES)
    assert ids(find(client, "iPhone 15 Pro Max 256GB"))[0] == "prd_3"
    assert ids(find(client, "iphone 15 pro max 256 gb"))[0] == "prd_3"


def test_us_1_2_ac1_price_from_text_filters_and_is_reported(client, index):
    index(HEADPHONES, CHEAP)
    r = find(client, "tai nghe dưới 50 đô")
    assert ids(r) == ["prd_2"]
    assert r.json()["understood"]["max_price_cents"] == 5000
    # Bộ lọc chọn tay thắng câu gõ
    assert set(ids(find(client, "tai nghe dưới 50 đô", max_price_cents=20000))) == {"prd_1", "prd_2"}


def test_us_1_3_filters_sort_and_facets(client, index):
    index(HEADPHONES, CHEAP, IPHONE)
    r = find(client, "headphones")
    assert {f["value"] for f in r.json()["facets"]["brands"]} >= {"Sony", "Acme"}
    assert "prd_2" not in ids(find(client, "headphones", brand="Sony"))
    assert "prd_3" not in ids(find(client, "headphones", category_id="cat_Electronics"))
    prices = [i["price_cents"] for i in find(client, "headphones", sort="price_asc").json()["items"]]
    assert prices == sorted(prices)


def test_us_1_3_ac2_no_result_suggests(client, index):
    index(HEADPHONES)
    body = find(client, "tai nge xyzzy", brand="Không có").json()
    assert body["items"] == [] and "tai nghe" in body["suggestions"]


def test_us_1_3_ac3_suggest_at_most_8(client, index):
    index(HEADPHONES, *(product(i, f"Tablet Case {i}") for i in range(10, 30)))
    items = client.get("/v1/search/suggest", params={"q": "ta"}).json()["items"]
    assert 0 < len(items) <= 8 and any(i["text"].startswith("tai nghe") for i in items)
    assert client.get("/v1/search/suggest", params={"q": "t"}).json()["items"] == []


def test_paging_covers_everything_once(client, index):
    index(*(product(i, f"Headphones model {i}") for i in range(25)))
    seen, token = [], None
    while True:
        r = find(client, "headphones", page_size=10, **({"page_token": token} if token else {}))
        seen += ids(r)
        token = r.json()["next_page_token"]
        if not token:
            break
    assert len(seen) == len(set(seen)) == 25


def test_older_product_event_is_ignored(client, index):
    index({**HEADPHONES, "version": 3, "price_cents": 100})
    index({**HEADPHONES, "version": 2, "price_cents": 999})
    assert find(client, "sony").json()["items"][0]["price_cents"] == 100


@pytest.mark.parametrize("stock_first", [True, False])
def test_stock_event_in_any_order(client, index, database, stock_first):
    from search.indexer import update_stock

    def stock(available, version):
        with database.factory() as s, s.begin():
            update_stock({"variant_id": "var_1", "available": available, "stock_version": version}, s)

    if stock_first:
        stock(0, 5)
        index(HEADPHONES)
    else:
        index(HEADPHONES)
        stock(0, 5)
    stock(9, 4)  # tới muộn
    assert find(client, "sony").json()["items"][0]["in_stock"] is False
    assert ids(find(client, "sony", in_stock=True)) == []
    stock(1, 6)


def test_hidden_product_disappears(client, index):
    index(HEADPHONES)
    index({**HEADPHONES, "status": "HIDDEN", "version": 2})
    assert ids(find(client, "sony")) == []


def test_served_event_is_masked_and_matches_schema(client, index, monkeypatch):
    from ecom_events import registry
    from search import events
    from search.settings import get_settings

    sent = []
    monkeypatch.setenv("PUBLISH_EVENTS", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(events, "get_producer", lambda: type("P", (), {
        "send": lambda self, envelope, key: sent.append((registry.encode(envelope), envelope, key))})())
    index(HEADPHONES)
    client.get("/v1/search", params={"q": "sony 0912345678"}, headers={"X-Session-Id": "sess-1"})
    [(_, envelope, key)] = sent
    assert key == envelope.session_id == "sess-1"
    assert "0912345678" not in str(envelope.payload) and envelope.payload["product_ids"][0] == "prd_1"


def test_ranker_experiment_logs_exposure(client, index, monkeypatch):
    """US-1.13: ranker theo nhóm của cookie khách; exposure ghi đúng ranker đã dùng."""
    from ecom_events import registry
    from search import events
    from search.settings import get_settings

    sent = []
    monkeypatch.setenv("PUBLISH_EVENTS", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(events, "get_producer", lambda: type("P", (), {
        "send": lambda self, envelope, key: (registry.encode(envelope), sent.append(envelope))})())
    index(HEADPHONES)
    rankers = {}
    for i in range(12):
        sent.clear()
        body = client.get("/v1/search", params={"q": "sony"}, headers={"X-Visitor-Id": f"v-{i}"}).json()
        served, exposure = sent
        assert exposure.topic == "experiment.exposure.logged.v1" and exposure.payload["unit_id"] == f"v-{i}"
        assert served.experiment_assignments == exposure.experiment_assignments
        rankers[exposure.payload["variant"]] = body["ranker_version"]
    assert rankers == {"control": "keyword-v1", "treatment": "hybrid-v1"}
    sent.clear()
    assert find(client, "sony").json()["ranker_version"] == "hybrid-v1"
    assert len(sent) == 1  # không có cookie khách: không vào thí nghiệm


def test_many_requests_do_not_starve_each_other(client, index):
    """Mỗi request giữ một kết nối chính trong khi chờ nhánh vector: đông hơn cả nhóm kết nối vẫn không kẹt."""
    from concurrent.futures import ThreadPoolExecutor

    from search.db import db, vector_engine

    index(HEADPHONES)
    assert vector_engine() is not db.engine
    with ThreadPoolExecutor(30) as pool:
        found = list(pool.map(lambda n: ids(find(client, "headphones", max_price_cents=10000 + n)), range(60)))
    assert found == [["prd_1"]] * 60


def test_vector_connection_scans_until_filters_are_satisfied(client):
    from search.db import vector_engine
    from sqlalchemy import text

    with vector_engine().connect() as connection:
        connection.execute(text("SELECT '[1]'::vector"))  # nạp pgvector, lúc đó tham số mới được kiểm
        assert connection.scalar(text("SHOW hnsw.iterative_scan")) == "relaxed_order"
        assert connection.scalar(text("SHOW hnsw.ef_search")) == "100"


def test_bad_input(client):
    assert find(client, "").status_code == 400
    assert find(client, "a" * 201).status_code == 400
    assert find(client, "a", page_token="zzz").json()["code"] == "INVALID_PAGE_TOKEN"


def test_openapi_is_committed(client):
    assert client.get("/ready").status_code == 200
    assert_openapi_committed(client.app, "search")
