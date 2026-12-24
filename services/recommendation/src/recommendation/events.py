"""`recsys.recommendation.served.v1` — gửi thẳng Kafka: log phục vụ, không phải thay đổi nghiệp vụ."""

import logging
from functools import lru_cache

from ecom_common.experiments import Choice
from ecom_events.envelope import Actor, build_envelope
from ecom_events.exposure import assignment, build_exposure
from ecom_events.producer import EventProducer, build_event_producer

from recommendation.experiment import SURFACE
from recommendation.settings import get_settings

logger = logging.getLogger(__name__)
TOPIC = "recsys.recommendation.served.v1"


@lru_cache(maxsize=1)
def get_producer() -> EventProducer:
    return build_event_producer(get_settings().schema_auto_register)


def served(*, response: dict, user_id: str | None, session_id: str | None,
           anonymous_id: str | None = None, choice: Choice | None = None) -> None:
    """Kafka lỗi thì mất event này và có log, không làm hỏng câu trả lời."""
    if not get_settings().publish_events:
        return
    try:
        payload = {k: response[k] for k in ("recommendation_id", "slot", "strategy", "model_version")}
        payload["product_ids"] = [i["product_id"] for i in response["items"]]
        envelope = build_envelope(TOPIC, payload, producer="recommendation", user_id=user_id, session_id=session_id,
                                  anonymous_id=anonymous_id, experiment_assignments=assignment(choice),
                                  actor=Actor(type="user", id=user_id or "anonymous"))
        get_producer().send(envelope, key=user_id or session_id or payload["recommendation_id"])
        if choice:
            get_producer().send(build_exposure(choice, surface=SURFACE, producer="recommendation", user_id=user_id,
                                               session_id=session_id, anonymous_id=anonymous_id), key=choice.unit_id)
    except Exception as exc:
        logger.warning("recommendation_event_failed", extra={"error": type(exc).__name__})
