"""Mã giảm giá (US-3.9)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from cart_order.models import Coupon
from cart_order.money import split


@pytest.fixture
def seller(client, shop):
    def _call(method, path="", body=None, as_="s-1", key=None, **claims):
        headers = shop.auth("seller-user", **{"azp": "seller", "roles": ("seller",), "seller_id": as_, **claims})
        return client.request(method, f"/v1/seller/coupons{path}", json=body, headers={**headers, "Idempotency-Key": key or str(uuid.uuid4())})

    return _call


@pytest.fixture
def coupon(seller):
    def _make(code="SAVE10", as_="s-1", status=201, **body):
        r = seller("POST", "", {"code": code, "kind": "percent", "value": 10, "max_redemptions": 5,
                                "ends_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(), **body}, as_=as_)
        assert r.status_code == status, r.text
        return r.json()

    return _make


@pytest.fixture
def preview(client, shop):
    return lambda code, user="u1": client.post("/v1/checkout:preview", headers=shop.auth(user), json={"coupon_code": code})


@pytest.fixture
def used(seller):
    return lambda: seller("GET").json()["items"][0]["redeemed_count"]


@pytest.mark.parametrize("total,weights", [(100, [333, 333, 334]), (1, [5, 5]), (999, [1, 998, 1]), (7, [7]), (0, [3, 4])])
def test_split_is_exact_and_never_exceeds_a_line(total, weights):
    parts = split(total, weights)
    assert sum(parts) == total and all(0 <= p <= w for p, w in zip(parts, weights))


def test_us_3_9_ac1_discount_applies_and_count_goes_up(coupon, preview, shop, seller, used):
    coupon()
    shop.add("var_a", 2)
    shop.add("var_b", 1)
    assert preview("save10").json() == {"subtotal_cents": 2250, "discount_cents": 225, "total_cents": 2025, "currency": "USD"}
    assert used() == 0  # xem trước không tốn lượt
    order_id = shop.checkout(2025, coupon_code="save10").json()["order_id"]
    order = shop.order(order_id)
    assert (order["total_cents"], order["discount_cents"], [i["discount_cents"] for i in order["items"]]) == (2025, 225, [200, 25])
    assert shop.payments.by_order[order_id]["amount_cents"] == 2025
    [placed] = shop.events("order.order.placed")
    assert placed["payload"]["coupon_id"] and [i["discount_cents"] for i in placed["payload"]["items"]] == [200, 25]
    [mine] = seller("GET").json()["items"]
    assert (mine["redeemed_count"], mine["discount_cents"], mine["status"]) == (1, 225, "ACTIVE")


def test_coupon_only_touches_goods_of_the_shop_that_pays_for_it(coupon, preview, shop, catalog, client):
    catalog.sellers["var_b"] = "s-2"
    coupon("SHOPTWO", as_="s-2", value=50)
    shop.add("var_a", 1)
    assert preview("SHOPTWO").json()["code"] == "COUPON_NOT_APPLICABLE"
    shop.add("var_b", 1)
    order_id = shop.checkout(1125, coupon_code="SHOPTWO", method="cod").json()["order_id"]
    assert [i["discount_cents"] for i in shop.order(order_id)["items"]] == [0, 125]
    for who, cents in (("s-1", 1000), ("s-2", 125)):
        headers = shop.auth("x", azp="seller", roles=("seller",), seller_id=who)
        assert client.get(f"/v1/seller/orders/{order_id}", headers=headers).json()["amount_cents"] == cents
        assert client.get("/v1/seller/sales", headers=headers).json()["revenue_cents"] == cents


def test_us_3_9_ac2_cancelled_order_gives_the_use_back_once(coupon, shop, used):
    coupon()
    shop.add()
    order_id = shop.checkout(900, coupon_code="SAVE10").json()["order_id"]
    assert used() == 1
    shop.cancel(order_id)
    shop.cancel(order_id)
    assert used() == 0
    shop.add()
    assert shop.checkout(900, coupon_code="SAVE10").status_code == 201  # dùng lại được


def test_us_3_9_ac3_bad_codes_are_refused_with_a_reason(coupon, preview, shop, database, seller):
    coupon("OLDCODE")
    coupon("TOOSMALL", min_order_cents=5000)
    coupon("LATER", starts_at=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat())
    coupon("ONCE", max_redemptions=1)
    shop.add(user="u2")
    assert shop.checkout(900, user="u2", coupon_code="ONCE").status_code == 201
    shop.add()
    with database.factory() as s, s.begin():
        row = s.query(Coupon).filter_by(code="OLDCODE").one()
        row.starts_at, row.ends_at = row.starts_at - timedelta(days=2), row.starts_at - timedelta(days=1)
    for code, reason in {"OLDCODE": "COUPON_EXPIRED", "TOOSMALL": "COUPON_MIN_ORDER", "LATER": "COUPON_NOT_FOUND",
                         "NOSUCH": "COUPON_NOT_FOUND", "ONCE": "COUPON_EXHAUSTED"}.items():
        assert preview(code).json()["code"] == reason
        r = shop.checkout(900, coupon_code=code)
        assert (r.status_code, r.json()["code"]) == (409, reason)
    assert shop.checkout(1000).status_code == 201  # bỏ mã thì vẫn đặt được, giỏ còn nguyên


def test_last_use_goes_to_exactly_one_customer(coupon, shop, used):
    coupon(max_redemptions=1)
    users = [f"c{i}" for i in range(6)]
    for u in users:
        shop.add(user=u)
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda u: shop.checkout(900, user=u, coupon_code="SAVE10"), users))
    assert codes == [201] + [409] * 5 and used() == 1
    assert shop.stock() == (10, 1)  # người trượt mã không giữ hàng


def test_one_use_per_customer(coupon, shop, preview):
    coupon()
    shop.add()
    shop.checkout(900, coupon_code="SAVE10")
    shop.add()
    assert preview("SAVE10").json()["code"] == "COUPON_ALREADY_USED"


def test_out_of_stock_order_does_not_use_the_code(coupon, shop, used, database):
    from cart_order.models import Stock

    coupon()
    shop.add(quantity=3)
    with database.factory() as s, s.begin():
        s.get(Stock, "var_a").on_hand = 1
    assert shop.checkout(2700, coupon_code="SAVE10").json()["code"] == "OUT_OF_STOCK" and used() == 0


def test_amount_and_cap(coupon, preview, shop):
    coupon("FIVEOFF", kind="amount", value=500, min_order_cents=900)
    coupon("CAPPED", value=50, max_discount_cents=120)
    shop.add()
    assert preview("FIVEOFF").json()["total_cents"] == 500
    assert preview("CAPPED").json()["total_cents"] == 880


@pytest.mark.parametrize("bad", [{"value": 91}, {"value": 0}, {"kind": "amount", "value": 500, "min_order_cents": 500}, {"code": "a b"},
                                 {"code": "abc"}, {"max_redemptions": 0}, {"ends_at": "2020-01-01T00:00:00Z"}, {"seller_id": "s-2"}])
def test_bad_terms(coupon, bad):
    coupon(status=400, **bad)


def test_codes_are_unique_and_shops_are_separate(coupon, seller, preview, shop):
    mine = coupon()
    assert coupon("save10", as_="s-2", status=409)["code"] == "COUPON_CODE_TAKEN"
    assert seller("GET", as_="s-2").json()["items"] == []
    assert seller("POST", f"/{mine['id']}:end", as_="s-2").status_code == 404
    assert seller("POST", f"/{mine['id']}:end").json()["status"] == "ENDED"
    shop.add()
    assert preview("SAVE10").json()["code"] == "COUPON_EXPIRED"


def test_who_may_manage_coupons(seller, shop, client):
    assert client.get("/v1/seller/coupons", headers=shop.auth()).json()["code"] == "SELLER_REQUIRED"
    assert seller("GET", azp="agent-seller", scope="order:read").json()["code"] == "SCOPE_REQUIRED"
    assert client.post("/v1/checkout:preview", headers=shop.agent("cart:read"), json={"coupon_code": "SAVE10"}).status_code == 403
