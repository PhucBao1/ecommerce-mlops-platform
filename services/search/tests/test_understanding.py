"""Hiểu truy vấn (US-1.1, US-1.2). Dùng từ điển thật ở configs/search."""

import pytest
from search.understanding import mask_pii, parse


@pytest.mark.parametrize(("query", "low", "high", "rest"), [
    ("tai nghe dưới $50", None, 5000, "tai nghe"),
    ("tai nghe dưới 50 đô", None, 5000, "tai nghe"),
    ("tai nghe duoi 50 do", None, 5000, "tai nghe"),
    ("headphones under 50", None, 5000, "headphones"),
    ("từ 20 đến 40 đô tai nghe", 2000, 4000, "tai nghe"),
    ("tai nghe $20-$40", 2000, 4000, "tai nghe"),
    ("laptop trên 1,000 usd", 100000, None, "laptop"),
    ("laptop dưới 1.000 đô", None, 100000, "laptop"),
    ("tai nghe 49.99$", None, 4999, "tai nghe"),
    ("tai nghe giá 50 usd", None, 5000, "tai nghe"),
])
def test_us_1_2_ac1_price(query, low, high, rest):
    p = parse(query)
    assert (p.min_price_cents, p.max_price_cents, p.text) == (low, high, rest)


@pytest.mark.parametrize("query", [
    "sạc 65W", "iPhone 15 Pro Max 256GB", "chair under 20 lbs", "tạ dưới 5kg", "ốp lưng iphone 13 đỏ",
    "đèn 40 độ", "tv 55 inch", "galaxy s21 5g",
])
def test_numbers_that_are_not_prices(query):
    p = parse(query)
    assert p.min_price_cents is None and p.max_price_cents is None and p.text == query.lower()


@pytest.mark.parametrize(("accented", "plain", "english"), [
    ("tai nghe chống ồn", "tai nghe chong on", "headphones noise cancelling"),
    ("ốp lưng iphone 13", "op lung iphone 13", "case iphone 13"),
    ("nồi chiên không dầu", "noi chien khong dau", "air fryer"),
    ("rèm cửa phòng ngủ", "rem cua phong ngu", "window curtains bedroom"),
    ("máy hút bụi cầm tay cho ô tô", "may hut bui cam tay cho o to", "handheld vacuum cleaner car"),
])
def test_us_1_1_ac2_same_keywords_with_and_without_diacritics(accented, plain, english):
    assert parse(accented).english == parse(plain).english == english


def test_accents_disambiguate():
    assert parse("bàn gỗ").english == "table wood"
    assert "table" not in parse("bán").english


def test_english_query_is_not_translated():
    assert parse("man in the high castle").english == "man in the high castle"
    assert parse("noise cancelling headphones").english == "noise cancelling headphones"


def test_single_vietnamese_word_without_accents():
    assert parse("goi").english == "pillow"
    assert parse("sac 65w").english == "charger 65w"


def test_model_names_and_units():
    p = parse("iPhone 15 Pro Max 256GB")
    assert p.english == "iphone 15 pro max 256gb" and "256 gb" in p.alternatives


def test_pii_is_masked():
    assert mask_pii("gọi 0912 345 678 hoặc a.b@mail.com") == "gọi [phone] hoặc [email]"
    assert mask_pii("iphone 15 256gb 1000") == "iphone 15 256gb 1000"


def test_us_1_1_ac3_model_code_is_detected():
    assert parse("sony wh-1000xm4").has_model_code and parse("B08N5WRWNW").has_model_code
    for q in ("iphone 15 pro max 256gb", "tai nghe chống ồn", "đèn 100w", "loa dưới 50 đô"):
        assert not parse(q).has_model_code, q
