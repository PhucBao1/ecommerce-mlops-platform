"""Consumer `review.review.submitted.v1` → điểm cảm xúc → ghi về service review (US-1.12 AC3).

Từ lát 4 đổi sang `review.review.moderated.v1`, để review rủi ro cao không vào đây.
"""

import os
from functools import lru_cache

from ecom_common.redis_client import get_redis
from ecom_common.service_client import ServiceClient, ServiceToken
from ecom_events.consumer import HANDLERS, RedisDedup, handler
from ecom_events.envelope import Envelope
from ecom_events.runner import run_worker

from nlp_api.sentiment import get_phobert, review_sentiment


@lru_cache(maxsize=1)
def reviews() -> ServiceClient:
    token = ServiceToken("svc-nlp", os.environ["SVC_CLIENT_SECRET"])
    return ServiceClient(os.getenv("REVIEW_URL", "http://review:8000"), token)


@handler("review.review.submitted.v1", group="nlp-sentiment")
def on_review(envelope: Envelope, _session) -> None:
    review = envelope.payload
    score, model = review_sentiment(review["content"], review["language"], review["rating"])
    # Ghi đè cùng một giá trị nên xử lý lại an toàn; lỗi thì consumer thử lại rồi mới vào DLQ
    reviews().request("PATCH", f"/v1/internal/reviews/{review['review_id']}/sentiment",
                      json={"score": score, "model": model}).raise_for_status()


def main() -> None:
    get_phobert()  # model hỏng thì dừng ngay, không đẩy cả hàng đợi sang DLQ
    run_worker("nlp", relay=False, dedup=RedisDedup(get_redis(db=0)), handlers=HANDLERS)


if __name__ == "__main__":
    main()
