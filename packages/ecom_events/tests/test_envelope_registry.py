from datetime import datetime

import pytest
from opentelemetry.sdk.trace import TracerProvider

from ecom_events import registry
from ecom_events.envelope import Actor, Envelope, build_envelope
from ecom_events.producer import SchemaIds, unframe
from ecom_events.testing import FakeKafkaProducer, InMemorySchemaRegistry


def test_build_envelope_fills_required_fields(make_envelope):
    env = make_envelope("/products/1")
    assert env.event_type == "track.page.viewed"
    assert env.schema_version == 1
    assert env.topic == "track.page.viewed.v1"
    assert env.occurred_at.tzinfo is not None
    assert len(env.trace_id) == 32 and env.event_id


def test_trace_id_comes_from_current_span(make_envelope):
    tracer = TracerProvider().get_tracer("t")
    with tracer.start_as_current_span("req") as span:
        env = make_envelope()
    assert env.trace_id == format(span.get_span_context().trace_id, "032x")


def test_track_events_require_session_id(make_envelope):
    with pytest.raises(ValueError, match="session_id"):
        make_envelope(session_id=None)


@pytest.mark.parametrize("topic", ["new_reviews", "shop.page.viewed.v1", "track.page.viewed", "Track.page.viewed.v1"])
def test_topic_must_follow_naming(topic):
    with pytest.raises(ValueError):
        registry.parse_topic(topic)


def test_naive_datetime_rejected(make_envelope):
    data = make_envelope().model_dump()
    data["occurred_at"] = datetime(2026, 12, 13, 10, 0)
    with pytest.raises(ValueError):
        Envelope(**data)


def test_encode_decode_roundtrip(make_envelope):
    env = make_envelope("/cart")
    back = Envelope(**registry.decode(env.topic, registry.encode(env)))
    assert back == env


def test_payload_not_matching_schema_raises():
    env = build_envelope(
        "track.page.viewed.v1", {"referrer": None},  # thiếu `page`
        producer="x", actor=Actor(type="system", id="x"), session_id="s",
    )
    with pytest.raises(Exception):
        registry.encode(env)


def test_unknown_topic_has_no_schema():
    with pytest.raises(KeyError):
        registry.schema_dict("order.order.exploded.v1")


def test_known_topics_and_composed_name():
    assert "track.page.viewed.v1" in registry.known_topics()
    s = registry.schema_dict("track.page.viewed.v1")
    assert (s["namespace"], s["name"]) == ("ecom.events.track", "PageViewedV1")


def test_frame_unframe(schema_ids):
    framed = schema_ids.frame("track.page.viewed.v1", b"abc")
    assert unframe(framed) == (schema_ids.get("track.page.viewed.v1"), b"abc")


def test_lookup_only_fails_when_schema_not_registered(make_envelope):
    ids = SchemaIds(InMemorySchemaRegistry(), auto_register=False)
    with pytest.raises(LookupError):
        ids.get("track.page.viewed.v1")


def test_producer_sends_framed_avro(make_envelope, schema_ids):
    from ecom_events.producer import EventProducer

    kafka = FakeKafkaProducer()
    env = make_envelope()
    EventProducer(kafka, schema_ids).send(env, key="s-1")
    [msg] = kafka.messages
    assert msg.topic == "track.page.viewed.v1" and msg.key == "s-1"
    _, data = unframe(msg.value)
    assert Envelope(**registry.decode(env.topic, data)) == env


def test_us_0_7_ac3_producer_does_not_fall_back_to_json(make_envelope):
    """US-0.7 AC3 (gửi thẳng): Registry không truy cập được → raise, không gửi gì."""
    from confluent_kafka.schema_registry import SchemaRegistryClient

    from ecom_events.producer import EventProducer

    kafka = FakeKafkaProducer()
    dead = SchemaIds(SchemaRegistryClient({"url": "http://127.0.0.1:1", "timeout": 1}))
    with pytest.raises(Exception):
        EventProducer(kafka, dead).send(make_envelope(), key="s-1")
    assert kafka.messages == []


def test_simulated_is_derived_from_ids():
    """US-1.14 AC2: event do saga phát sau cũng mang cờ, vì suy từ ID chứ không từ request."""
    from ecom_common.experiments import Choice
    from ecom_events.envelope import Actor, build_envelope
    from ecom_events.exposure import build_exposure

    payload = {"page": "/", "referrer": None}
    actor = Actor(type="user", id="anonymous")
    real = build_envelope("track.page.viewed.v1", payload, producer="t", actor=actor, session_id="s-1")
    fake = build_envelope("track.page.viewed.v1", payload, producer="t", actor=actor, session_id="s-1", user_id="sim-7")
    assert (real.simulated, fake.simulated) == (False, True)
    exposure = build_exposure(Choice("e", "control", "anonymous_id", "sim-v1", {}), surface="storefront.search",
                              producer="search", anonymous_id="sim-v1")
    assert exposure.simulated and exposure.experiment_assignments[0].variant == "control"
    assert registry.decode(exposure.topic, registry.encode(exposure))["payload"]["unit_id"] == "sim-v1"
