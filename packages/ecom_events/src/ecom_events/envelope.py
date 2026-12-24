"""Envelope bắt buộc của mọi event (EVENT_GUIDELINES mục 3)."""

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, field_validator

from ecom_events.registry import parse_topic


class Actor(BaseModel):
    """Ai gây ra event: người bấm, agent bấm hộ (`on_behalf_of`), hoặc hệ thống."""

    model_config = ConfigDict(frozen=True)

    type: Literal["user", "agent", "system"]
    id: str
    on_behalf_of: str | None = None


class ExperimentAssignment(BaseModel):
    model_config = ConfigDict(frozen=True)

    experiment_id: str
    variant: str


# Simulator đặt tiền tố này cho mọi ID nó tạo. ID người dùng thật do Keycloak sinh (UUID) nên không trùng;
# suy từ ID thì event do saga phát sau này (không còn request gốc) vẫn mang cờ đúng.
SIMULATED_PREFIX = "sim-"


class Envelope(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: str
    event_type: str
    schema_version: int
    occurred_at: datetime
    producer: str
    trace_id: str
    actor: Actor
    user_id: str | None = None
    session_id: str | None = None
    anonymous_id: str | None = None
    simulated: bool = False
    experiment_assignments: list[ExperimentAssignment] = []
    payload: dict[str, Any]

    @field_validator("occurred_at")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("occurred_at phải có múi giờ (UTC)")
        # Avro timestamp-millis: cắt về mili giây để đọc lại ra đúng giá trị
        return v.astimezone(timezone.utc).replace(microsecond=v.microsecond // 1000 * 1000)

    @property
    def topic(self) -> str:
        return f"{self.event_type}.v{self.schema_version}"


def current_trace_id() -> str:
    """trace_id của span OTel hiện tại; không có span thì sinh mới để vẫn nối được log."""
    ctx = trace.get_current_span().get_span_context()
    if ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return uuid.uuid4().hex


def build_envelope(
    topic: str,
    payload: dict[str, Any],
    *,
    producer: str,
    actor: Actor,
    user_id: str | None = None,
    session_id: str | None = None,
    anonymous_id: str | None = None,
    experiment_assignments: list[ExperimentAssignment] | None = None,
    occurred_at: datetime | None = None,
    event_id: str | None = None,
) -> Envelope:
    """Tạo envelope cho `topic` dạng `<domain>.<entity>.<event>.v<n>`."""
    t = parse_topic(topic)
    if t.domain == "track" and not session_id:
        raise ValueError("event track.* bắt buộc có session_id")
    return Envelope(
        event_id=event_id or str(uuid.uuid4()),
        event_type=t.event_type,
        schema_version=t.version,
        occurred_at=occurred_at or datetime.now(timezone.utc),
        producer=producer,
        trace_id=current_trace_id(),
        actor=actor,
        user_id=user_id,
        session_id=session_id,
        anonymous_id=anonymous_id,
        simulated=any((i or "").startswith(SIMULATED_PREFIX) for i in (user_id, session_id, anonymous_id)),
        experiment_assignments=experiment_assignments or [],
        payload=payload,
    )
