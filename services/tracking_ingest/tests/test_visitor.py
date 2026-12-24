"""US-1.13, US-1.14 AC2: cookie khách và cờ mô phỏng có trong event."""

from datetime import datetime, timezone


def test_visitor_and_simulated_flag(client, sent):
    def post(visitor):
        body = {"session_id": "sess-0123456789", "events": [{
            "event": "track.page.viewed.v1", "occurred_at": datetime.now(timezone.utc).isoformat(),
            "properties": {"page": "/", "referrer": None}}]}
        assert client.post("/v1/track", json=body, headers={"X-Visitor-Id": visitor}).json()["accepted"] == 1
        return sent.decode(sent.kafka.messages[-1])

    assert (post("v-1").anonymous_id, post("v-1").simulated) == ("v-1", False)
    assert post("sim-v-1").simulated is True
