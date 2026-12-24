"""Service recommendation (US-1.5; design doc recsys-v2)."""

import itertools
from datetime import datetime, timedelta, timezone

import pytest
from conftest import product
from ecom_common.testing import assert_openapi_committed

NOW = datetime.now(timezone.utc)
ORDERS = itertools.count(1)


def ids(response):
    return [i["product_id"] for i in response["items"]]


def stock(emit, i, available, version=1, kind="adjusted"):
    emit(f"inventory.stock.{kind}.v1", {"variant_id": f"var_{i}", "available": available, "stock_version": version})


def viewed(emit, i, **kw):
    emit("track.product.viewed.v1", {"product_id": f"prd_{i}", "source": "browse"}, **kw)


def order(emit, name, *items, order_id=None, **kw):
    order_id = order_id or f"ord_{next(ORDERS)}"
    emit(f"order.order.{name}.v1", {"order_id": order_id, "items": [{"product_id": f"prd_{i}"} for i in items]}, session=None, **kw)
    return order_id


def add_new(emit, title="Fresh A thing", key="new", **changes):
    """Hàng thêm sau lúc train, đi qua consumer rồi job tính vector."""
    from recommendation.consumers import embed_new_items

    emit("catalog.product.upserted.v1", product(key, title=title, **changes))
    return embed_new_items()


def test_us_1_5_ac1_history_in_stock_not_bought(emit, recommend):
    viewed(emit, 0)
    order(emit, "confirmed", 1)
    stock(emit, 2, 0)
    r = recommend(user="u1", top_k=8)
    assert r["strategy"] == "personalized"
    assert len(r["items"]) == 8
    assert not {"prd_0", "prd_1", "prd_2"} & set(ids(r))
    assert set(ids(r)[:3]) == {"prd_3", "prd_4", "prd_5"}  # cùng sở thích lên trước
    assert r["items"][0]["reason"].startswith("Vì bạn quan tâm “Product")
    assert r["items"][-1]["reason"] == "Có thể bạn thích"  # khác nhánh danh mục: không nhận vơ lý do


def test_us_1_5_ac2_new_user_or_opted_out_gets_trending(emit, recommend):
    assert ids(recommend(user="new", top_k=3)) == ["prd_11", "prd_10", "prd_9"]
    viewed(emit, 0)
    r = recommend(user="u1", personalize=False, top_k=3)
    assert r["strategy"] == "trending" and ids(r) == ["prd_11", "prd_10", "prd_9"]


def test_guest_history_follows_session_and_login(emit, recommend):
    viewed(emit, 0, user=None, session="sid-guest-1")
    assert recommend(session="sid-guest-1")["strategy"] == "personalized"
    assert recommend(session="sid-guest-2")["strategy"] == "trending"
    assert recommend(user="u9", session="sid-guest-1")["strategy"] == "personalized"


def test_low_rating_removes_product_from_taste(emit, recommend):
    viewed(emit, 0)
    emit("review.review.submitted.v1", {"product_id": "prd_0", "rating": 1}, session=None)
    r = recommend(user="u1", top_k=12)
    assert r["strategy"] == "trending" and "prd_0" not in ids(r)


def test_cancelled_order_can_still_shape_taste(emit, recommend, database):
    from recommendation.models import Activity
    from sqlalchemy import select

    order(emit, "confirmed", 0)
    order(emit, "cancelled", 0)
    with database.factory() as s:
        assert s.scalar(select(Activity.purchased)) is False


def test_added_to_cart_counts_as_history(emit, recommend):
    emit("track.cart_item.added.v1", {"variant_id": "var_7", "quantity": 1, "source": "browse"})
    assert set(ids(recommend(user="u1", top_k=2))) <= {f"prd_{i}" for i in range(6, 12)}


def test_similar_skips_out_of_stock_and_inactive(emit, recommend):
    assert ids(recommend("pdp.similar", product_id="prd_0")) == ["prd_1", "prd_2", "prd_3", "prd_4", "prd_5"]
    stock(emit, 1, 5)
    stock(emit, 1, 0, version=3, kind="reserved")
    stock(emit, 1, 5, version=2, kind="released")  # tới muộn
    emit("catalog.product.upserted.v1", product(2, status="INACTIVE", version=2))
    assert ids(recommend("pdp.similar", product_id="prd_0")) == ["prd_3", "prd_4", "prd_5"]
    assert ids(recommend("pdp.similar", product_id="prd_unknown")) == []


def test_new_product_is_recommended_without_retraining(emit, recommend, embedder):
    assert add_new(emit) == 1
    # Trang của nó có khối tương tự, và nó vào khối tương tự của món cùng loại
    assert set(ids(recommend("pdp.similar", product_id="prd_new"))) == {f"prd_{i}" for i in range(6)}
    assert "prd_new" in ids(recommend("pdp.similar", product_id="prd_0"))
    assert ids(recommend("cart.complements", cart_product_ids=["prd_new"])) == []
    # Người thích nhóm A thấy nó trước nhóm B
    viewed(emit, 0)
    shown = ids(recommend(user="u1", top_k=12))
    assert "prd_new" in shown and shown.index("prd_new") < min(shown.index(f"prd_{i}") for i in range(6, 12) if f"prd_{i}" in shown)


def test_viewing_a_new_product_personalizes(emit, recommend, embedder):
    add_new(emit, title="Fresh B thing")
    viewed(emit, "new")
    r = recommend(user="u1", top_k=1)
    assert r["strategy"] == "personalized" and int(ids(r)[0].removeprefix("prd_")) >= 6


def test_new_product_vector_follows_content(emit, recommend, embedder, database):
    from recommendation.models import Item

    add_new(emit)
    assert add_new(emit, version=2) == 0 and embedder.calls == 1  # chỉ đổi giá: giữ vector cũ
    # Đổi nội dung: chưa tính lại thì không gợi ý theo nội dung cũ
    emit("catalog.product.upserted.v1", product("new", title="Now B thing", version=3))
    assert ids(recommend("pdp.similar", product_id="prd_new")) == []
    from recommendation.consumers import embed_new_items
    assert embed_new_items() == 1 and embedder.calls == 2
    with database.factory() as s:
        assert s.get(Item, "prd_0").embedding is None  # món có sẵn trong mô hình thì không tính


def test_hidden_new_product_is_not_shown(emit, recommend, embedder):
    add_new(emit)
    emit("catalog.product.upserted.v1", product("new", title="Fresh A thing", status="HIDDEN", version=2))
    assert "prd_new" not in ids(recommend("pdp.similar", product_id="prd_0"))


def test_new_product_borrows_vector_and_popularity(model_dir):
    import numpy as np
    from recommendation.engine import BORROW_FROM, Engine, NewItem

    rng = np.random.default_rng(0)
    n, weight = 40, 0.1
    count = np.arange(n)
    unit = lambda x: (x / np.linalg.norm(x, axis=1, keepdims=True)).astype(np.float32)  # noqa: E731
    base = Engine.load(model_dir)
    text, vectors = unit(rng.normal(size=(n, 4))), unit(rng.normal(size=(n, 4)))
    empty = np.full((n, 3), -1, np.int32)
    engine = Engine([str(i) for i in range(n)], "v", base.arrays | {
        "text": text, "item_vectors": vectors, "popularity": (weight * np.log1p(count)).astype(np.float32),
        "leaf": np.zeros(n, int), "branch": np.zeros(n, int), "trending": np.ones(n, np.float32), "cohesion": np.ones(n, np.float32),
        "complement": empty, "complement_score": empty.astype(np.float32)})
    new = engine.with_new_items([NewItem("x", ["Shop", "C", "Unseen"], text[0]), NewItem("3", [], text[0])])
    near = np.argsort(-(text @ text[0]))[:BORROW_FROM]
    mean = vectors[near].mean(0)
    assert new.ids[n:] == ["x"]  # "3" đã có trong mô hình
    np.testing.assert_allclose(new.arrays["item_vectors"][n], mean / np.linalg.norm(mean), atol=1e-5)
    assert new.arrays["cohesion"][n] == pytest.approx(np.linalg.norm(mean), abs=1e-5)  # để không chiếm khối tương tự
    assert new.arrays["popularity"][n] == pytest.approx(weight * np.log1p(count[near].mean()), abs=1e-4)
    assert new.arrays["leaf"][n] == 4 and new.arrays["branch"][n] == 2  # danh mục chưa từng thấy


def test_trending_follows_real_buyers(emit, recommend):
    """US-1.5 AC2: hàng thịnh hành theo người mua trên sàn, nền là số của Amazon."""
    for user in range(6):
        order(emit, "confirmed", 10, user=f"b{user}")
    for _ in range(20):
        order(emit, "confirmed", 0, user="fan")  # một người mua 20 lần vẫn là một người
    order(emit, "confirmed", 3, user="old", occurred_at=NOW - timedelta(days=40))
    r = recommend(user="new", top_k=12)
    assert ids(r)[:2] == ["prd_10", "prd_11"]  # 10 + 6 > 11
    scores = {i["product_id"]: i["score"] for i in r["items"]}
    assert scores["prd_10"] == pytest.approx(16) and scores["prd_3"] == pytest.approx(3)
    assert scores.get("prd_0", 1) == pytest.approx(1)


def test_cancelled_order_is_not_trending(emit, recommend):
    for user in range(6):
        order(emit, "confirmed", 10, user=f"b{user}", order_id=f"o{user}")
    # Hai topic đọc song song: có đơn mà event hủy tới trước
    for user in range(6):
        order(emit, "cancelled", 10, user=f"b{user}", order_id=f"o{user}")
    order(emit, "cancelled", 10, user="late", order_id="o-late")
    order(emit, "confirmed", 10, user="late", order_id="o-late")
    assert ids(recommend(user="new", top_k=2)) == ["prd_11", "prd_10"]


def test_refresh_failure_keeps_serving(emit, client, monkeypatch):
    from recommendation.live import Live

    monkeypatch.setenv("LIVE_REFRESH_SECONDS", "0")
    called = []
    monkeypatch.setattr(Live, "refresh", lambda self: called.append(1) or 1 / 0)
    for _ in range(2):
        assert client.post("/v1/recommendations", json={"slot": "home.for_you"}).status_code == 200
    assert called


def test_complements_add_up_over_cart(emit, recommend):
    r = recommend("cart.complements", cart_product_ids=["prd_0", "prd_1"])
    assert ids(r) == ["prd_7", "prd_6"]  # 0,4 + 0,3 > 0,5; sản phẩm đã ở trong giỏ thì bỏ
    assert r["items"][0]["reason"] == "Hay được mua cùng “Product 0”"
    assert ids(recommend("cart.complements", cart_product_ids=["prd_11"])) == []


def test_served_event_has_no_guessing(emit, recommend, sent):
    r = recommend(user="u1", session="sid-12345678", top_k=2)
    [event] = sent
    assert event.user_id == "u1" and event.payload["recommendation_id"] == r["recommendation_id"]
    assert event.payload["product_ids"] == ids(r)


def test_home_diversity_experiment(emit, client, sent):
    """US-1.13: giới hạn mỗi danh mục theo biến thể; model test có 3 sản phẩm mỗi danh mục."""
    widest = {}
    for i in range(12):
        sent.clear()
        r = client.post("/v1/recommendations", json={"slot": "home.for_you", "top_k": 12}, headers={"X-Visitor-Id": f"v-{i}"})
        served, exposure = sent
        leaves = [int(p.removeprefix("prd_")) // 3 for p in ids(r.json())]
        widest[exposure.payload["variant"]] = max(leaves.count(x) for x in leaves)
        assert served.anonymous_id == f"v-{i}" and served.experiment_assignments == exposure.experiment_assignments
    assert widest == {"control": 3, "treatment": 2}


@pytest.mark.parametrize("body", [
    {"slot": "home.for_you", "user_id": "u2"}, {"slot": "home.for_you", "customer_id": "u2"},
    {"slot": "pdp.similar"}, {"slot": "cart.complements"}, {"slot": "x"}, {"slot": "home.for_you", "top_k": 31}])
def test_bad_requests(client, body):
    assert client.post("/v1/recommendations", json=body).status_code == 400


def test_bad_token_is_not_a_guest(client):
    r = client.post("/v1/recommendations", json={"slot": "home.for_you"}, headers={"Authorization": "Bearer x"})
    assert r.status_code == 401


def test_old_activity_is_forgotten(emit, database):
    from recommendation.consumers import forget_old_activity

    viewed(emit, 0, occurred_at=NOW - timedelta(days=100))
    viewed(emit, 1, occurred_at=NOW)
    assert forget_old_activity() == 1


def test_ready_needs_model(client, monkeypatch, tmp_path):
    from recommendation.engine import get_engine
    from recommendation.settings import get_settings

    assert client.get("/ready").status_code == 200
    monkeypatch.setenv("MODEL_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_engine.cache_clear()
    assert client.get("/ready").json()["reason"] == "model"


def test_openapi_is_committed(client):
    assert_openapi_committed(client.app, "recommendation")
