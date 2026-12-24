"""US-0.9 AC1: event track.page.viewed.v1 vào Kafka với session_id và envelope đủ trường."""

from datetime import datetime, timedelta, timezone

import pytest
from conftest import bearer, make_token
from ecom_common.experiments import Experiment, assign

SESSION = "sess-0123456789"


def page_view(page="/", **kw):
    return {
        "event": "track.page.viewed.v1",
        "occurred_at": kw.pop("occurred_at", datetime.now(timezone.utc).isoformat()),
        "properties": {"page": page, "referrer": None, **kw},
    }


def post(client, events, headers=None, **body):
    return client.post("/v1/track", json={"session_id": SESSION, "events": events, **body}, headers=headers or {})


def test_us_0_9_ac1_page_viewed_reaches_topic_with_full_envelope(client, sent):
    r = post(client, [page_view("/")])
    assert r.status_code == 202
    assert r.json() == {"accepted": 1, "rejected": []}
    (msg,) = sent.kafka.messages
    assert msg.topic == "track.page.viewed.v1"
    assert msg.key == SESSION
    env = sent.decode(msg)
    assert env.session_id == SESSION
    assert env.event_type == "track.page.viewed" and env.schema_version == 1
    assert env.producer == "tracking-ingest"
    assert env.event_id and len(env.trace_id) == 32
    assert env.actor.type == "user" and env.actor.id == "anonymous"
    assert env.user_id is None
    assert env.payload == {"page": "/", "referrer": None}


def test_logged_in_user_id_comes_from_jwt(client, sent):
    r = post(client, [page_view()], headers=bearer(make_token(sub="u-77")))
    assert r.status_code == 202
    env = sent.decode(sent.kafka.messages[0])
    assert env.user_id == "u-77" and env.actor.id == "u-77"


def test_user_id_in_body_is_rejected(client, sent):
    """Danh tính chỉ lấy từ JWT — body mang user_id là 422, không gửi gì."""
    assert post(client, [page_view()], user_id="u-evil").status_code == 422
    assert sent.kafka.messages == []


def test_agent_token_forbidden(client):
    agent = make_token(sub="u-3", azp="agent-buyer")
    assert post(client, [page_view()], headers=bearer(agent)).status_code == 403


def test_invalid_token_401(client):
    assert post(client, [page_view()], headers=bearer("not-a-jwt")).status_code == 401


def test_bad_events_dropped_individually(client, sent):
    r = post(client, [
        page_view("/a"),
        {"event": "track.unknown.thing.v1", "occurred_at": "2026-12-15T00:00:00Z", "properties": {}},
        page_view("/b", email="a@b.c"),  # thuộc tính ngoài schema (có thể là PII) → bỏ
        {"event": "track.page.viewed.v1", "occurred_at": "2026-12-15T00:00:00Z", "properties": {"page": 42}},
        page_view("/c"),
    ])
    assert r.status_code == 202
    assert r.json() == {
        "accepted": 2,
        "rejected": [
            {"index": 1, "code": "UNKNOWN_EVENT"},
            {"index": 2, "code": "UNKNOWN_PROPERTY"},
            {"index": 3, "code": "INVALID_PROPERTIES"},
        ],
    }
    assert [sent.decode(m).payload["page"] for m in sent.kafka.messages] == ["/a", "/c"]


def test_occurred_at_clamped_to_five_minutes(client, sent):
    now = datetime.now(timezone.utc)
    post(client, [page_view(occurred_at=(now - timedelta(days=3)).isoformat()),
                  page_view(occurred_at=(now + timedelta(hours=1)).isoformat())])
    got = [sent.decode(m).occurred_at for m in sent.kafka.messages]
    assert now - timedelta(minutes=5, seconds=5) <= got[0] <= now
    assert now <= got[1] <= now + timedelta(minutes=5, seconds=5)


def test_batch_limits(client):
    assert post(client, []).status_code == 422
    assert post(client, [page_view()] * 51).status_code == 422
    assert post(client, [page_view()] * 50).status_code == 202


@pytest.fixture
def experiments():
    return [
        Experiment(id="by-user-v1", salt="aaaaaaaa11", allocation={"control": 50, "treatment": 50}),
        Experiment(id="by-session-v1", salt="bbbbbbbb22", unit="session_id",
                   allocation={"control": 50, "treatment": 50}),
    ]


def test_us_0_9_experiment_assignments_attached(client, sent, experiments):
    post(client, [page_view()])
    post(client, [page_view()], headers=bearer(make_token(sub="u-9")))
    anon, user = (sent.decode(m) for m in sent.kafka.messages)
    assert [(a.experiment_id, a.variant) for a in anon.experiment_assignments] == [
        ("by-session-v1", assign(experiments[1], SESSION))
    ]
    assert {a.experiment_id: a.variant for a in user.experiment_assignments} == {
        "by-user-v1": assign(experiments[0], "u-9"),
        "by-session-v1": assign(experiments[1], SESSION),
    }


def test_health_ready_metrics(client, monkeypatch, tmp_path):
    from tracking_ingest import ingest
    from tracking_ingest.settings import get_settings

    monkeypatch.setenv("EXPERIMENTS_DIR", str(tmp_path))
    get_settings.cache_clear()
    ingest._experiments.cache_clear()
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}
    post(client, [page_view()])
    assert 'tracking_events_total{event="track.page.viewed.v1",outcome="accepted",simulated="false"}' in client.get("/metrics").text
    get_settings.cache_clear()
