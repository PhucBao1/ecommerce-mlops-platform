"""POST /v1/track — nhận lô event từ BFF, kiểm theo schema, gắn envelope, gửi Kafka `track.*.v1`.

Design doc: docs/design/tracking-and-experiment.md mục 4.1 (US-0.9 AC1).
"""

import logging
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated, Any

from ecom_common.auth import AuthError, JWTVerifier, Principal, get_verifier
from ecom_common.experiments import Experiment, assignments, load_experiments
from ecom_events import registry
from ecom_events.envelope import Actor, ExperimentAssignment, build_envelope
from ecom_events.producer import EventProducer, build_event_producer
from fastapi import APIRouter, Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import Counter
from pydantic import BaseModel, ConfigDict, Field

from tracking_ingest.settings import Settings, get_settings

logger = logging.getLogger(__name__)
router = APIRouter()

PRODUCER = "tracking-ingest"
MAX_BATCH = 50  # design doc 4.1; lô lớn hơn → 422
EVENTS = Counter("tracking_events_total", "Event tracking nhận được", ["event", "outcome", "simulated"])


class TrackEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: str = Field(examples=["track.page.viewed.v1"])
    occurred_at: datetime
    properties: dict[str, Any] = {}


class TrackBatch(BaseModel):
    # extra="forbid": danh tính chỉ lấy từ JWT — body có user_id là 422 (CLAUDE.md)
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=8, max_length=64)
    events: list[TrackEvent] = Field(min_length=1, max_length=MAX_BATCH)


class Rejected(BaseModel):
    index: int
    code: str


class TrackResult(BaseModel):
    accepted: int
    rejected: list[Rejected]


def track_topics() -> frozenset[str]:
    return frozenset(t for t in registry.known_topics() if t.startswith("track."))


def payload_fields(topic: str) -> set[str]:
    for field in registry.schema_dict(topic)["fields"]:
        if field["name"] == "payload":
            return {f["name"] for f in field["type"]["fields"]}
    raise KeyError(topic)


_bearer = HTTPBearer(auto_error=False)


def optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    verifier: JWTVerifier = Depends(get_verifier),
) -> Principal | None:
    """Khách chưa đăng nhập vẫn được track (không token). Có token thì phải hợp lệ và là của user."""
    if credentials is None:
        return None
    principal = verifier.verify(credentials.credentials)
    if principal.is_agent:
        raise AuthError(403, "USER_TOKEN_REQUIRED", "Tracking giao diện chỉ nhận token của người dùng")
    return principal


@lru_cache(maxsize=1)
def _experiments(directory: str) -> tuple[Experiment, ...]:
    return tuple(load_experiments(directory))


def get_experiments(settings: Settings = Depends(get_settings)) -> tuple[Experiment, ...]:
    return _experiments(settings.experiments_dir)


def get_producer(request: Request) -> EventProducer:
    producer = getattr(request.app.state, "producer", None)
    if producer is None:
        settings = get_settings()
        producer = request.app.state.producer = build_event_producer(settings.schema_auto_register)
    return producer


def clamp(occurred_at: datetime, now: datetime, skew: timedelta) -> datetime:
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)
    return min(max(occurred_at, now - skew), now + skew)


@router.post("/v1/track", status_code=202, response_model=TrackResult)
def track(
    batch: TrackBatch,
    x_visitor_id: Annotated[str | None, Header(max_length=64)] = None,
    user: Principal | None = Depends(optional_user),
    producer: EventProducer = Depends(get_producer),
    experiments: tuple[Experiment, ...] = Depends(get_experiments),
    settings: Settings = Depends(get_settings),
) -> TrackResult:
    user_id = user.user_id if user else None
    exp = [
        ExperimentAssignment(experiment_id=e, variant=v)
        for e, v in assignments(list(experiments), {"user_id": user_id, "session_id": batch.session_id,
                                                    "anonymous_id": x_visitor_id})
    ]
    actor = Actor(type="user", id=user_id or "anonymous")
    now, skew = datetime.now(timezone.utc), timedelta(seconds=settings.max_clock_skew_seconds)
    allowed = track_topics()

    rejected: list[Rejected] = []
    envelopes = []
    for i, ev in enumerate(batch.events):
        # Event sai bị bỏ riêng, không làm hỏng cả lô (design doc 4.1)
        if ev.event not in allowed:
            code = "UNKNOWN_EVENT"
        elif not set(ev.properties) <= payload_fields(ev.event):
            code = "UNKNOWN_PROPERTY"  # thuộc tính ngoài schema có thể mang PII → bỏ
        else:
            envelope = build_envelope(
                ev.event,
                ev.properties,
                producer=PRODUCER,
                actor=actor,
                user_id=user_id,
                session_id=batch.session_id,
                anonymous_id=x_visitor_id,
                experiment_assignments=exp,
                occurred_at=clamp(ev.occurred_at, now, skew),
            )
            try:
                registry.encode(envelope)
            except Exception:
                code = "INVALID_PROPERTIES"
            else:
                envelopes.append(envelope)
                continue
        rejected.append(Rejected(index=i, code=code))
        EVENTS.labels(ev.event if ev.event in allowed else "unknown", "rejected", "").inc()

    # Schema Registry/Kafka lỗi → raise (500), BFF bỏ lô; không gửi JSON thay thế (US-0.7 AC3)
    for envelope in envelopes:
        producer.send(envelope, key=batch.session_id)
        EVENTS.labels(envelope.topic, "accepted", str(envelope.simulated).lower()).inc()
    return TrackResult(accepted=len(envelopes), rejected=rejected)
