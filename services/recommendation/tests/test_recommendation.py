"""Service recommendation (US-1.5; design doc recsys-v2)."""

from datetime import datetime, timedelta, timezone

import pytest
from ecom_common.testing import assert_openapi_committed

NOW = datetime.now(timezone.utc)


def ids(response):
    return [i["product_id"] for i in response["items"]]


def stock(emit, i, available, version=1, kind="adjusted"):
    emit(f"inventory.stock.{kind}.v1", {"variant_id": f"var_{i}", "available": available, "stock_version": version})


def viewed(emit, i, **kw):
    emit("track.product.viewed.v1", {"product_id": f"prd_{i}", "source": "browse"}, **kw)


def order(emit, name, *items):
    emit(f"order.order.{name}.v1", {"items": [{"product_id": f"prd_{i}"} for i in items]}, session=None)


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
    emit("catalog.product.upserted.v1", {"product_id": "prd_2", "variant_id": "var_2", "title": "x", "status": "INACTIVE", "version": 2})
    assert ids(recommend("pdp.similar", product_id="prd_0")) == ["prd_3", "prd_4", "prd_5"]
    assert ids(recommend("pdp.similar", product_id="prd_unknown")) == []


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
