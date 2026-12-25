"""Đăng ký virtual key của từng service vào LiteLLM (design doc llm-gateway mục 4.2).

Chạy một lần sau khi gateway healthy (container `llm-gateway-init` trong core.yml),
chạy lại an toàn: key đã có thì chỉ cập nhật ngân sách/model.

Giá trị key do `.env` quyết định (`LITELLM_KEY_<SERVICE>`, bắt đầu bằng `sk-`) để
service đọc cùng biến đó — không phải copy key từ UI. Biến trống → bỏ qua service.
Chỉ dùng thư viện chuẩn: chạy được trong image LiteLLM, không cài thêm gì.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

GATEWAY_URL = os.getenv("LLM_GATEWAY_URL", "http://llm-gateway:4000").rstrip("/")
MASTER_KEY = os.environ["LITELLM_MASTER_KEY"]

# (alias, biến env chứa key, biến env ngân sách USD, mặc định, alias model được gọi)
KEYS = [
    ("agent-buyer", "LITELLM_KEY_AGENT_BUYER", "LLM_BUDGET_AGENT_BUYER_USD", 5.0,
     ["chat-default", "chat-cheap", "chat-local"]),
    ("eval", "LITELLM_KEY_EVAL", "LLM_BUDGET_EVAL_USD", 5.0,
     ["chat-default", "chat-cheap", "judge", "chat-reasoning"]),
    ("enrichment-jobs", "LITELLM_KEY_ENRICHMENT", "LLM_BUDGET_ENRICHMENT_USD", 5.0, ["chat-default"]),
]
BUDGET_DURATION = os.getenv("LLM_BUDGET_DURATION", "1mo")


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"{GATEWAY_URL}{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {MASTER_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def ensure_key(alias: str, key: str, budget: float, models: list[str]) -> None:
    spec = {
        "key_alias": alias,
        "max_budget": budget,
        "budget_duration": BUDGET_DURATION,
        "models": models,
        "metadata": {"service": alias},
    }
    status, _ = call("GET", f"/key/info?key={key}")
    if status == 200:
        status, body = call("POST", "/key/update", {"key": key, **spec})
        action = "cập nhật"
    else:
        status, body = call("POST", "/key/generate", {"key": key, **spec})
        action = "tạo"
    if status != 200:
        sys.exit(f"bootstrap_keys: {action} key {alias} lỗi HTTP {status}: {body}")
    print(f"bootstrap_keys: {action} key {alias} (max_budget={budget} USD/{BUDGET_DURATION})")


def main() -> None:
    for alias, key_env, budget_env, default_budget, models in KEYS:
        key = os.getenv(key_env, "")
        if not key:
            print(f"bootstrap_keys: bỏ qua {alias} ({key_env} trống)")
            continue
        if not key.startswith("sk-"):
            sys.exit(f"bootstrap_keys: {key_env} phải bắt đầu bằng 'sk-'")
        ensure_key(alias, key, float(os.getenv(budget_env, default_budget)), models)


if __name__ == "__main__":
    main()
