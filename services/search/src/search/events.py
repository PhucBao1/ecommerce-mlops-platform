"""`search.query.served.v1` — gửi thẳng Kafka (service không có DB nghiệp vụ, EVENT_GUIDELINES mục 5)."""

import logging
from functools import lru_cache

from ecom_events.envelope import Actor, build_envelope
from ecom_events.producer import EventProducer, build_event_producer

from search.settings import get_settings
from search.understanding import mask_pii

logger = logging.getLogger(__name__)
TOPIC = "search.query.served.v1"


@lru_cache(maxsize=1)
def get_producer() -> EventProducer:
    return build_event_producer(get_settings().schema_auto_register)


def query_served(*, search_request_id: str, session_id: str | None, query: str, english: str, ranker: str,
                 product_ids: list[str], total: int, offset: int, latency_ms: int) -> None:
    """Không bao giờ làm hỏng câu trả lời tìm kiếm: Kafka lỗi thì mất event này, có log."""
    if not get_settings().publish_events:
        return
    try:
        envelope = build_envelope(TOPIC, {
            "search_request_id": search_request_id, "query": mask_pii(query),
            "query_english": mask_pii(english), "ranker_version": ranker,
            "product_ids": product_ids[:20], "total": total, "offset": offset, "latency_ms": latency_ms,
        }, producer="search", actor=Actor(type="user", id="anonymous"), session_id=session_id)
        get_producer().send(envelope, key=session_id or search_request_id)
    except Exception as exc:
        logger.warning("search_event_failed", extra={"error": type(exc).__name__})
