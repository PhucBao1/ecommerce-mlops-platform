import atexit

from ecom_common import kafka


class _FakeProducer:
    def __init__(self, conf=None, remaining=0):
        self.conf = conf
        self.remaining = remaining
        self.flushed_with = None

    def flush(self, timeout):
        self.flushed_with = timeout
        return self.remaining


def test_build_producer_merges_conf(monkeypatch):
    monkeypatch.setattr(kafka, "Producer", _FakeProducer)
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092")
    p = kafka.build_producer({"acks": "all"})
    assert p.conf == {"bootstrap.servers": "kafka-1:9092", "acks": "all"}


def test_extra_conf_overrides_bootstrap(monkeypatch):
    monkeypatch.setattr(kafka, "Producer", _FakeProducer)
    p = kafka.build_producer({"bootstrap.servers": "other:9092"})
    assert p.conf["bootstrap.servers"] == "other:9092"


def test_flush_producer_reports_remaining(caplog):
    p = _FakeProducer(remaining=3)
    assert kafka.flush_producer(p, "recsys_producer", timeout=5) == 3
    assert p.flushed_with == 5
    assert "recsys_producer_flush_incomplete remaining=3" in caplog.text


def test_flush_on_exit_registers_atexit(monkeypatch):
    registered = []
    monkeypatch.setattr(atexit, "register", lambda *a: registered.append(a))
    p = _FakeProducer()
    kafka.flush_on_exit(p, "feedback_producer")
    assert registered == [(kafka.flush_producer, p, "feedback_producer")]
