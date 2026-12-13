"""Outbox + relay trên PostgreSQL thật (Testcontainers)."""

from datetime import datetime, timedelta, timezone

import pytest
from confluent_kafka.schema_registry import SchemaRegistryClient
from sqlalchemy import func, select

from ecom_events.consumer import DUPLICATE, PROCESSED, Decoder, EventProcessor, Handler
from ecom_events.outbox import OutboxEvent, add_event
from ecom_events.producer import SchemaIds
from ecom_events.relay import OutboxRelay
from ecom_events.testing import FakeKafkaProducer


def _rows(session_factory):
    with session_factory() as s:
        return s.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).all()


def test_relay_publishes_in_order_and_marks(session_factory, schema_ids, make_envelope):
    with session_factory() as s, s.begin():
        for page in ("/a", "/b", "/c"):
            add_event(s, make_envelope(page), key="s-1")
    kafka = FakeKafkaProducer()
    relay = OutboxRelay(session_factory, kafka, schema_ids)

    assert relay.run_once() == 3
    assert relay.run_once() == 0
    assert [m.topic for m in kafka.messages] == ["track.page.viewed.v1"] * 3
    assert all(r.published_at is not None for r in _rows(session_factory))


def test_us_0_7_ac1_rollback_sends_nothing(session_factory, schema_ids, make_envelope):
    """US-0.7 AC1: transaction nghiệp vụ rollback → relay không gửi event nào."""
    with pytest.raises(RuntimeError):
        with session_factory() as s, s.begin():
            add_event(s, make_envelope(), key="s-1")
            raise RuntimeError("lỗi nghiệp vụ")
    kafka = FakeKafkaProducer()

    assert OutboxRelay(session_factory, kafka, schema_ids).run_once() == 0
    assert kafka.messages == [] and _rows(session_factory) == []


def test_us_0_7_ac3_registry_down_event_stays_in_outbox(session_factory, schema_ids, make_envelope):
    """US-0.7 AC3: Registry không truy cập được → không gửi JSON thay thế; event nằm lại outbox."""
    with session_factory() as s, s.begin():
        add_event(s, make_envelope(), key="s-1")
    kafka = FakeKafkaProducer()
    dead = SchemaIds(SchemaRegistryClient({"url": "http://127.0.0.1:1", "timeout": 1}))

    assert OutboxRelay(session_factory, kafka, dead).run_once() == 0
    assert kafka.messages == []
    [row] = _rows(session_factory)
    assert row.published_at is None and row.attempts == 1

    # Registry sống lại → gửi bình thường
    assert OutboxRelay(session_factory, kafka, schema_ids).run_once() == 1
    assert len(kafka.messages) == 1


def test_delivery_failure_keeps_row(session_factory, schema_ids, make_envelope):
    with session_factory() as s, s.begin():
        add_event(s, make_envelope(), key="s-1")
    assert OutboxRelay(session_factory, FakeKafkaProducer(fail=True), schema_ids).run_once() == 0
    [row] = _rows(session_factory)
    assert row.published_at is None and row.attempts == 1


def test_us_0_7_ac2_relay_crash_before_mark_consumer_processes_once(
    session_factory, sr, schema_ids, make_envelope, monkeypatch
):
    """US-0.7 AC2: relay dừng sau khi gửi Kafka, trước khi đánh dấu → gửi lại, consumer xử lý 1 lần."""
    with session_factory() as s, s.begin():
        add_event(s, make_envelope("/x"), key="s-1")
    kafka = FakeKafkaProducer()
    relay = OutboxRelay(session_factory, kafka, schema_ids)

    def crash(_rows):
        raise RuntimeError("relay chết")

    monkeypatch.setattr(relay, "_mark_published", crash)
    with pytest.raises(RuntimeError):
        relay.run_once()
    monkeypatch.undo()
    assert relay.run_once() == 1
    assert len(kafka.messages) == 2  # cùng event gửi 2 lần

    seen = []
    processor = EventProcessor(
        Handler("track.page.viewed.v1", "test-group", lambda env, session: seen.append(env.event_id)),
        Decoder(sr), FakeKafkaProducer(), session_factory=session_factory, backoff=(),
    )
    results = [processor.process(m.topic, m.key, m.value) for m in kafka.messages]

    assert results == [PROCESSED, DUPLICATE]
    assert len(seen) == 1


def test_handler_failure_rolls_back_dedup_claim(session_factory, sr, schema_ids, make_envelope):
    """Handler lỗi → claim `processed_events` rollback cùng transaction → lần sau vẫn xử lý."""
    from ecom_events.consumer import ProcessedEvent
    from ecom_events.producer import EventProducer

    kafka = FakeKafkaProducer()
    EventProducer(kafka, schema_ids).send(make_envelope(), key="s-1")
    calls = []

    def flaky(env, session):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("tạm thời")

    processor = EventProcessor(
        Handler("track.page.viewed.v1", "g", flaky), Decoder(sr), FakeKafkaProducer(),
        session_factory=session_factory, backoff=(0,), sleep=lambda _: None,
    )
    [m] = kafka.messages
    assert processor.process(m.topic, m.key, m.value) == PROCESSED
    assert len(calls) == 2
    with session_factory() as s:
        assert s.scalar(select(func.count()).select_from(ProcessedEvent)) == 1


def test_cleanup_removes_old_published(session_factory, schema_ids, make_envelope):
    with session_factory() as s, s.begin():
        add_event(s, make_envelope(), key="s-1")
        add_event(s, make_envelope(), key="s-2")
    relay = OutboxRelay(session_factory, FakeKafkaProducer(), schema_ids)
    relay.run_once()
    with session_factory() as s, s.begin():
        s.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).first().published_at = (
            datetime.now(timezone.utc) - timedelta(days=8)
        )
    assert relay.cleanup() == 1
    assert len(_rows(session_factory)) == 1
