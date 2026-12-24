"""
Load test cho trợ lý mua sắm (services/agent). **Gọi LLM thật nên tốn tiền**: chạy ít user, thời gian ngắn.

Agent không mở cổng ra ngoài, nên trỏ thẳng IP container (Linux):
    set -a; . ./data/dev/local.env; set +a
    locust -f tools/loadtest/agent.py --headless -u 3 -r 1 -t 2m \\
        --host "http://$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' agent-api):8003"

Lúc bắt đầu, script tạo 50 user trong realm `ecom` qua admin API (KEYCLOAK_ADMIN_USER/PASSWORD) rồi lấy token qua
client `dev-cli`. Chỉ dùng với Keycloak dev. Báo riêng thời gian tới chữ đầu tiên (SLO < 3 s) và cả lượt.
"""

import json
import os
import random
import threading
import time
import uuid

import requests
from locust import HttpUser, between, events, task

_RUN_PREFIX = str(random.randint(100000, 999999))
LOADTEST_USERNAMES = [f"lt{_RUN_PREFIX}u{i}" for i in range(50)]
_LOADTEST_PASSWORD = uuid.uuid4().hex

OIDC_ISSUER = os.getenv("OIDC_ISSUER", "http://auth.localhost/realms/ecom")
_KC_BASE = OIDC_ISSUER.split("/realms/")[0]
_TOKEN_URL = f"{OIDC_ISSUER}/protocol/openid-connect/token"


def _admin_token() -> str:
    resp = requests.post(
        f"{_KC_BASE}/realms/master/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": os.getenv("KEYCLOAK_ADMIN_USER", "admin"),
            "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"],
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


@events.test_start.add_listener
def _create_loadtest_users(environment, **kwargs):
    headers = {"Authorization": f"Bearer {_admin_token()}"}
    for username in LOADTEST_USERNAMES:
        resp = requests.post(
            f"{_KC_BASE}/admin/realms/ecom/users",
            headers=headers,
            json={
                "username": username,
                "enabled": True,
                "email": f"{username}@example.test",
                "emailVerified": True,
                "firstName": "Load",
                "lastName": "Test",
                "credentials": [
                    {"type": "password", "value": _LOADTEST_PASSWORD, "temporary": False}
                ],
            },
            timeout=10,
        )
        if resp.status_code not in (201, 409):
            resp.raise_for_status()


class _TokenCache:
    """Token theo username, lấy lại khi còn < 30 s (access token sống 5 phút)."""

    def __init__(self):
        self._tokens: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def get(self, username: str) -> str:
        with self._lock:
            token, expires_at = self._tokens.get(username, ("", 0.0))
            if time.time() < expires_at - 30:
                return token
        resp = requests.post(
            _TOKEN_URL,
            data={
                "grant_type": "password",
                "client_id": "dev-cli",
                "username": username,
                "password": _LOADTEST_PASSWORD,
            },
            timeout=10,
        )
        resp.raise_for_status()
        body = resp.json()
        with self._lock:
            self._tokens[username] = (body["access_token"], time.time() + body["expires_in"])
        return body["access_token"]


_tokens = _TokenCache()

QUESTIONS = {
    "policy": ["Đổi trả trong bao nhiêu ngày?", "Có những cách thanh toán nào?", "Giao hàng mất bao lâu?"],
    "search": ["Tìm tai nghe chống ồn dưới 100 đô", "Có máy xay sinh tố nào dưới 50 đô không?", "Tìm bàn phím cơ giá rẻ"],
    "recommend": ["Gợi ý cho mình vài món hợp với mình"],
}


class AgentUser(HttpUser):
    wait_time = between(5, 15)

    def on_start(self):
        # Trần chi phí và rate limit tính theo user, nên mỗi khách mô phỏng dùng một tài khoản riêng
        self.username = LOADTEST_USERNAMES.pop()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {_tokens.get(self.username)}"}

    def _ask(self, kind: str) -> None:
        created = self.client.post("/v1/conversations", json={}, headers=self._headers(), name="create conversation")
        if not created.ok:
            return
        start, first_text, error = time.perf_counter(), None, None
        with self.client.post(
            f"/v1/conversations/{created.json()['id']}/messages", json={"text": random.choice(QUESTIONS[kind])},
            headers=self._headers(), stream=True, catch_response=True, name=f"send ({kind}): headers",
        ) as resp:
            if not resp.ok:
                resp.failure(f"HTTP {resp.status_code}")
                return
            for line in resp.iter_lines():
                if not line.startswith(b"data: {"):
                    continue
                chunk = json.loads(line[6:])
                if chunk["type"] == "text-delta" and first_text is None:
                    first_text = time.perf_counter()
                elif chunk["type"] == "error":
                    error = RuntimeError(chunk["errorText"])
            resp.success()
        for name, end in ((f"{kind}: first text", first_text), (f"{kind}: whole turn", time.perf_counter())):
            if end is not None:
                self.environment.events.request.fire(request_type="SSE", name=name, response_time=(end - start) * 1000,
                                                     response_length=0, exception=error)

    @task(3)
    def policy(self):
        self._ask("policy")

    @task(5)
    def search(self):
        self._ask("search")

    @task(1)
    def recommend(self):
        self._ask("recommend")
