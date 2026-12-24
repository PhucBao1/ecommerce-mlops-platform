"""`search.query.served.v1` — gửi thẳng Kafka (service không có DB nghiệp vụ, EVENT_GUIDELINES mục 5)."""

import logging
from functools import lru_cache

from ecom_common.experiments import Choice
from ecom_events.envelope import Actor, build_envelope
from ecom_events.exposure import assignment, build_exposure
from ecom_events.producer import EventProducer, build_event_producer

from search.experiment import SURFACE
from search.settings import get_settings
from search.understanding import mask_pii

logger = logging.getLogger(__name__)
TOPIC = "search.query.served.v1"


@lru_cache(maxsize=1)
def get_producer() -> EventProducer:
    return build_event_producer(get_settings().schema_auto_register)


def query_served(*, search_request_id: str, session_id: str | None, anonymous_id: str | None = None,
                 choice: Choice | None = None, query: str, english: str, ranker: str,
                 product_ids: list[str], total: int, offset: int, latency_ms: int) -> None:
    """Không bao giờ làm hỏng câu trả lời tìm kiếm: Kafka lỗi thì mất event này, có log."""
    if not get_settings().publish_events:
        return
    try:
        envelope = build_envelope(TOPIC, {
            "search_request_id": search_request_id, "query": mask_pii(query),
            "query_english": mask_pii(english), "ranker_version": ranker,
            "product_ids": product_ids[:20], "total": total, "offset": offset, "latency_ms": latency_ms,
        }, producer="search", actor=Actor(type="user", id="anonymous"), session_id=session_id,
            anonymous_id=anonymous_id, experiment_assignments=assignment(choice))
        get_producer().send(envelope, key=session_id or search_request_id)
        if choice:
            get_producer().send(build_exposure(choice, surface=SURFACE, producer="search", session_id=session_id,
                                               anonymous_id=anonymous_id), key=choice.unit_id)
    except Exception as exc:
        logger.warning("search_event_failed", extra={"error": type(exc).__name__})
