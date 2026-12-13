import json
import threading

import pytest

from ecom_events import consumer
from ecom_events.consumer import (
    DLQ, DUPLICATE, PROCESSED, Decoder, EventProcessor, Handler, RedisDedup, consumer_conf,
)
from ecom_events.producer import EventProducer
from ecom_events.testing import FakeKafkaProducer


class _FakeRedis:
    def __init__(self):
        self.data = {}

    def exists(self, k):
        return int(k in self.data)

    def set(self, k, v, nx=False, ex=None):
        if nx and k in self.data:
            return None
        self.data[k] = (v, ex)
        return True


@pytest.fixture
def sent(make_envelope, schema_ids):
    kafka = FakeKafkaProducer()
    EventProducer(kafka, schema_ids).send(make_envelope("/p"), key="s-1")
    return kafka.messages[0]


def _processor(sr, func, dlq=None, dedup=None, backoff=(1, 5, 30), sleeps=None):
    return EventProcessor(
        Handler("track.page.viewed.v1", "g", func), Decoder(sr), dlq or FakeKafkaProducer(),
        dedup=dedup or RedisDedup(_FakeRedis()), backoff=backoff,
        sleep=(sleeps.append if sleeps is not None else (lambda _: None)),
    )


def test_redis_dedup_processes_once(sr, sent):
    calls = []
    p = _processor(sr, lambda env, s: calls.append(env.payload["page"]))
    assert p.process(sent.topic, sent.key, sent.value) == PROCESSED
    assert p.process(sent.topic, sent.key, sent.value) == DUPLICATE
    assert calls == ["/p"]


def test_redis_dedup_ttl_7_days():
    r = _FakeRedis()
    RedisDedup(r).mark("g", "e1")
    assert r.data["processed:g:e1"][1] == 7 * 24 * 3600


def test_retry_with_backoff_then_dlq(sr, sent):
    dlq, sleeps = FakeKafkaProducer(), []

    def boom(env, s):
        raise ValueError("hỏng")

    p = _processor(sr, boom, dlq=dlq, sleeps=sleeps)
    assert p.process(sent.topic, sent.key, sent.value) == DLQ
    assert sleeps == [1, 5, 30]
    [msg] = dlq.messages
    body = json.loads(msg.value)
    assert msg.topic == "track.page.viewed.v1.dlq"
    assert (body["stage"], body["attempts"]) == ("handle", 4)
    assert body["envelope"]["payload"]["page"] == "/p"
    assert "hỏng" in body["error"]


def test_failed_event_not_marked_processed(sr, sent):
    r = _FakeRedis()

    def boom(env, s):
        raise ValueError("x")

    _processor(sr, boom, dedup=RedisDedup(r), backoff=()).process(sent.topic, sent.key, sent.value)
    assert r.data == {}


def test_undecodable_message_goes_to_dlq(sr):
    dlq = FakeKafkaProducer()
    p = _processor(sr, lambda e, s: None, dlq=dlq)
    assert p.process("track.page.viewed.v1", b"k", b"{\"json\": true}") == DLQ
    body = json.loads(dlq.messages[0].value)
    assert body["stage"] == "decode" and body["envelope"] is None and body["raw_value_b64"]


def test_processor_needs_exactly_one_dedup(sr):
    with pytest.raises(ValueError):
        EventProcessor(Handler("track.page.viewed.v1", "g", print), Decoder(sr), FakeKafkaProducer())


def test_handler_decorator_validates_topic():
    before = len(consumer.HANDLERS)

    @consumer.handler("track.page.viewed.v1", group="g")
    def on_view(env, session):
        pass

    assert consumer.HANDLERS[-1].func is on_view
    del consumer.HANDLERS[before:]
    with pytest.raises(ValueError):
        consumer.handler("new_reviews", group="g")


def test_consumer_conf_manual_commit_earliest(monkeypatch):
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "k:9092")
    conf = consumer_conf("g")
    assert conf["enable.auto.commit"] is False
    assert conf["auto.offset.reset"] == "earliest"
    assert conf["bootstrap.servers"] == "k:9092"


def test_run_commits_after_processing(sr, sent):
    stop, order = threading.Event(), []

    class _Msg:
        def error(self): return None
        def topic(self): return sent.topic
        def key(self): return sent.key
        def value(self): return sent.value

    class _Consumer:
        def __init__(self): self.msgs = [_Msg()]
        def subscribe(self, topics): order.append(("subscribe", topics))
        def poll(self, timeout):
            if not self.msgs:
                stop.set()
                return None
            return self.msgs.pop()
        def commit(self, message, asynchronous): order.append(("commit", asynchronous))

    p = _processor(sr, lambda env, s: order.append(("handle", env.payload["page"])))
    consumer.run(_Consumer(), p, stop)
    assert order == [("subscribe", ["track.page.viewed.v1"]), ("handle", "/p"), ("commit", False)]
