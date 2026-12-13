"""Polling publisher: đẩy outbox lên Kafka (design doc 4.2).

Một tiến trình mỗi service, cùng image với lệnh khác. `FOR UPDATE SKIP LOCKED`
cho phép chạy 2 relay không gửi trùng cùng lúc; relay chết sau khi gửi mà trước
khi đánh dấu thì event gửi lại lần nữa → consumer phải idempotent.
"""

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from confluent_kafka import Producer
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from ecom_events.outbox import OutboxEvent
from ecom_events.producer import SchemaIds

logger = logging.getLogger(__name__)


class OutboxRelay:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        producer: Producer,
        schema_ids: SchemaIds,
        batch_size: int = 100,
        delivery_timeout: float = 10.0,
        retention: timedelta = timedelta(days=7),
    ):
        self.session_factory = session_factory
        self.producer = producer
        self.schema_ids = schema_ids
        self.batch_size = batch_size
        self.delivery_timeout = delivery_timeout
        self.retention = retention

    def run_once(self) -> int:
        """Gửi một lô; trả số event đã đánh dấu gửi xong.

        Dừng ở event lỗi đầu tiên để không gửi event sau vượt event trước.
        """
        with self.session_factory() as session, session.begin():
            rows = session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None))
                .order_by(OutboxEvent.id)
                .limit(self.batch_size)
                .with_for_update(skip_locked=True)
            ).all()
            if not rows:
                return 0

            errors: dict[int, str] = {}
            sent: list[OutboxEvent] = []
            for row in rows:
                try:
                    value = self.schema_ids.frame(row.topic, row.payload_avro)
                except Exception as exc:  # Schema Registry lỗi / chưa đăng ký schema
                    row.attempts += 1
                    logger.warning("outbox_schema_error id=%s topic=%s err=%s", row.id, row.topic, exc)
                    break
                self.producer.produce(
                    row.topic, key=row.key, value=value, on_delivery=self._on_delivery(row.id, errors)
                )
                sent.append(row)

            remaining = self.producer.flush(self.delivery_timeout)
            published = []
            for row in sent:
                if remaining == 0 and row.id not in errors:
                    published.append(row)
                else:
                    row.attempts += 1
                    logger.warning("outbox_delivery_failed id=%s err=%s", row.id, errors.get(row.id, "timeout"))
            self._mark_published(published)
            return len(published)

    @staticmethod
    def _on_delivery(row_id: int, errors: dict[int, str]):
        def callback(err, _msg):
            if err is not None:
                errors[row_id] = str(err)

        return callback

    def _mark_published(self, rows: list[OutboxEvent]) -> None:
        now = datetime.now(timezone.utc)
        for row in rows:
            row.published_at = now

    def cleanup(self, now: datetime | None = None) -> int:
        """Xoá dòng đã gửi quá `retention`."""
        cutoff = (now or datetime.now(timezone.utc)) - self.retention
        with self.session_factory() as session, session.begin():
            result = session.execute(delete(OutboxEvent).where(OutboxEvent.published_at < cutoff))
            return result.rowcount or 0

    def run_forever(self, stop: threading.Event, cleanup_every: float = 3600.0) -> None:
        """Chu kỳ 200 ms khi có việc, 1 s khi rảnh."""
        last_cleanup = 0.0
        while not stop.is_set():
            try:
                n = self.run_once()
            except Exception:
                logger.exception("outbox_relay_error")
                n = 0
            if time.monotonic() - last_cleanup > cleanup_every:
                self.cleanup()
                last_cleanup = time.monotonic()
            stop.wait(0.2 if n else 1.0)
