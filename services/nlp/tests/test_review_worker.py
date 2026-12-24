"""US-1.12 AC3: review mới có điểm cảm xúc. PhoBERT thật kiểm ở `tools/scripts/check_sentiment.py`."""

import httpx
import pytest
from ecom_events.envelope import Actor, build_envelope
from nlp_api import review_worker, sentiment


def event(**payload):
    return build_envelope("review.review.submitted.v1", {
        "review_id": "rev_1", "product_id": "prd_a", "order_id": "ord_1", "rating": 1, "content": "tệ",
        "language": "vi", "is_verified_purchase": True, **payload,
    }, producer="review", actor=Actor(type="user", id="u1"))


@pytest.fixture
def sent(monkeypatch):
    calls = []

    class Reviews:
        status = 204

        def request(self, method, path, **kw):
            calls.append((method, path, kw["json"]))
            return httpx.Response(self.status, request=httpx.Request(method, f"http://review{path}"))

    fake = Reviews()
    monkeypatch.setattr(review_worker, "reviews", lambda: fake)
    monkeypatch.setattr(sentiment, "get_phobert", lambda: type("M", (), {"score": staticmethod(lambda _: -0.8)}))
    return fake, calls


def test_us_1_12_ac3_vietnamese_uses_model(sent):
    review_worker.on_review(event(), None)
    assert sent[1] == [("PATCH", "/v1/internal/reviews/rev_1/sentiment", {"score": -0.8, "model": sentiment.PHOBERT})]


@pytest.mark.parametrize("rating, score", [(1, -1), (3, 0), (5, 1)])
def test_english_falls_back_to_rating_and_says_so(sent, rating, score):
    review_worker.on_review(event(language="en", rating=rating), None)
    assert sent[1][0][2] == {"score": score, "model": "rating"}


def test_unaccented_vietnamese_uses_rating(sent):
    review_worker.on_review(event(content="dung mua phi tien", rating=1), None)
    assert sent[1][0][2] == {"score": -1, "model": "rating"}


def test_failed_write_is_retried(sent):
    sent[0].status = 503
    with pytest.raises(httpx.HTTPStatusError):  # consumer của ecom_events thử lại khi có lỗi
        review_worker.on_review(event(), None)
