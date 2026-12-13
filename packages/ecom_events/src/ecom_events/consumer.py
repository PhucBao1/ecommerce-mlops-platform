"""Consumer idempotent (design doc 4.3).

- Có DB: ghi `processed_events` **trong cùng transaction** với tác dụng nghiệp vụ;
  trùng `(consumer_group, event_id)` thì bỏ qua.
- Không có DB (Feast, cache): Redis `SET NX` TTL 7 ngày.
- Lỗi: retry theo `backoff` (mặc định 1/5/30 s) rồi gửi `<topic>.dlq`.
- Commit offset sau khi xử lý xong (at-least-once), `auto.offset.reset=earliest`.
"""

import base64
import json
import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Protocol

from confluent_kafka import Consumer, Producer
from confluent_kafka.schema_registry import SchemaRegistryClient
from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Mapped, mapped_column

from ecom_common.config import get_settings
from ecom_events import registry
from ecom_events.envelope import Envelope
from ecom_events.outbox import Base
from ecom_events.producer import unframe

logger = logging.getLogger(__name__)

DEDUP_TTL_SECONDS = 7 * 24 * 3600


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    consumer_group: Mapped[str] = mapped_column(String(255), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- đăng ký handler

@dataclass(frozen=True)
class Handler:
    topic: str
    group: str
    func: Callable


HANDLERS: list[Handler] = []


def handler(topic: str, group: str):
    """`@handler("payment.payment.succeeded.v1", group="cart-order-saga")`.

    Hàm nhận `(envelope, session)`; consumer không có DB nhận `session=None`.
    """
    registry.parse_topic(topic)

    def deco(func):
        HANDLERS.append(Handler(topic, group, func))
        return func

    return deco


# ---------------------------------------------------------------- giải mã

class Decoder:
    """Avro → Envelope; schema lúc ghi lấy từ Registry theo id (cache)."""

    def __init__(self, client: SchemaRegistryClient):
        self.client = client
        self._writers: dict[int, dict] = {}

    def decode(self, topic: str, value: bytes) -> Envelope:
        schema_id, data = unframe(value)
        if schema_id not in self._writers:
            self._writers[schema_id] = json.loads(self.client.get_schema(schema_id).schema_str)
        return Envelope(**registry.decode(topic, data, self._writers[schema_id]))


# ---------------------------------------------------------------- khử trùng

class RedisDedup:
    """Cho consumer không có DB. Đánh dấu **sau** khi xử lý thành công để lỗi thì còn retry."""

    def __init__(self, client, ttl: int = DEDUP_TTL_SECONDS):
        self.client = client
        self.ttl = ttl

    def _key(self, group: str, event_id: str) -> str:
        return f"processed:{group}:{event_id}"

    def seen(self, group: str, event_id: str) -> bool:
        return bool(self.client.exists(self._key(group, event_id)))

    def mark(self, group: str, event_id: str) -> None:
        self.client.set(self._key(group, event_id), 1, nx=True, ex=self.ttl)


def claim_in_session(session, group: str, event_id: str) -> bool:
    """Chèn `processed_events` trong transaction đang mở; False nếu đã xử lý (PostgreSQL)."""
    stmt = (
        pg_insert(ProcessedEvent)
        .values(consumer_group=group, event_id=event_id)
        .on_conflict_do_nothing(index_elements=["consumer_group", "event_id"])
        .returning(ProcessedEvent.event_id)
    )
    return session.execute(stmt).scalar() is not None


class _Dedup(Protocol):
    def seen(self, group: str, event_id: str) -> bool: ...
    def mark(self, group: str, event_id: str) -> None: ...


# ---------------------------------------------------------------- xử lý

PROCESSED, DUPLICATE, DLQ = "processed", "duplicate", "dlq"


class EventProcessor:
    def __init__(
        self,
        handler: Handler,
        decoder: Decoder,
        dlq_producer: Producer,
        *,
        session_factory=None,
        dedup: _Dedup | None = None,
        backoff: tuple[float, ...] = (1, 5, 30),
        sleep: Callable[[float], None] = time.sleep,
    ):
        if (session_factory is None) == (dedup is None):
            raise ValueError("Cần đúng một trong session_factory (DB) hoặc dedup (Redis)")
        self.handler = handler
        self.decoder = decoder
        self.dlq_producer = dlq_producer
        self.session_factory = session_factory
        self.dedup = dedup
        self.backoff = backoff
        self.sleep = sleep

    def process(self, topic: str, key: bytes | None, value: bytes) -> str:
        try:
            envelope = self.decoder.decode(topic, value)
        except Exception as exc:
            self._send_dlq(topic, key, value, None, exc, stage="decode", attempts=1)
            return DLQ

        attempts = 0
        while True:
            attempts += 1
            try:
                return self._handle_once(envelope)
            except Exception as exc:
                if attempts > len(self.backoff):
                    self._send_dlq(topic, key, value, envelope, exc, stage="handle", attempts=attempts)
                    return DLQ
                logger.warning("event_handle_retry topic=%s event_id=%s attempt=%d err=%s",
                               topic, envelope.event_id, attempts, exc)
                self.sleep(self.backoff[attempts - 1])

    def _handle_once(self, envelope: Envelope) -> str:
        group = self.handler.group
        if self.session_factory is not None:
            with self.session_factory() as session, session.begin():
                if not claim_in_session(session, group, envelope.event_id):
                    logger.info("event_duplicate_skipped group=%s event_id=%s", group, envelope.event_id)
                    return DUPLICATE
                self.handler.func(envelope, session)
            return PROCESSED
        if self.dedup.seen(group, envelope.event_id):
            logger.info("event_duplicate_skipped group=%s event_id=%s", group, envelope.event_id)
            return DUPLICATE
        self.handler.func(envelope, None)
        self.dedup.mark(group, envelope.event_id)
        return PROCESSED

    def _send_dlq(self, topic, key, value, envelope, exc, *, stage, attempts) -> None:
        body = {
            "envelope": envelope.model_dump(mode="json") if envelope else None,
            "raw_value_b64": None if envelope else base64.b64encode(value).decode(),
            "error": f"{type(exc).__name__}: {exc}",
            "stage": stage,
            "attempts": attempts,
            "consumer_group": self.handler.group,
            "failed_at": datetime.now(timezone.utc).isoformat(),
        }
        self.dlq_producer.produce(f"{topic}.dlq", key=key, value=json.dumps(body).encode())
        self.dlq_producer.flush(10)
        logger.error("event_sent_to_dlq topic=%s stage=%s err=%s", topic, stage, exc)


def consumer_conf(group: str, extra: dict | None = None) -> dict:
    conf = {
        "bootstrap.servers": get_settings().kafka_bootstrap_servers,
        "group.id": group,
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
    }
    conf.update(extra or {})
    return conf


def run(consumer: Consumer, processor: EventProcessor, stop: threading.Event, poll_timeout: float = 1.0) -> None:
    """Vòng lặp: poll → xử lý → commit offset của message đó (đồng bộ)."""
    consumer.subscribe([processor.handler.topic])
    while not stop.is_set():
        msg = consumer.poll(poll_timeout)
        if msg is None:
            continue
        if msg.error():
            logger.warning("kafka_consumer_error err=%s", msg.error())
            continue
        processor.process(msg.topic(), msg.key(), msg.value())
        consumer.commit(message=msg, asynchronous=False)
