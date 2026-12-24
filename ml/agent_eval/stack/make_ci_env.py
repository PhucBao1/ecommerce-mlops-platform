"""Env cho stack eval trong CI: `.env.example` với bí mật ngẫu nhiên cho từng lần chạy. In ra stdout.

    python ml/agent_eval/stack/make_ci_env.py > /tmp/eval.env
"""

import os
import re
import secrets
from pathlib import Path

SECRET = re.compile(r"(PASSWORD|SECRET\w*|_KEY\w*)$")
FROM_CI = ("OPENAI_API_KEY",)  # khóa thật, chỉ có khi repo đã đặt secret

for line in (Path(__file__).parents[3] / ".env.example").read_text(encoding="utf-8").splitlines():
    name, eq, _ = line.partition("=")
    if not eq or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        continue
    if name in FROM_CI:
        line = f"{name}={os.getenv(name, '')}"
    elif name.startswith("LITELLM_") and "KEY" in name:
        line = f"{name}=sk-{secrets.token_hex(24)}"
    elif SECRET.search(name) or name.startswith(("KC_CLIENT_SECRET", "NEXTAUTH_SECRET")):
        line = f"{name}={secrets.token_hex(24)}"
    elif name == "LLM_GATEWAY_CONFIG":
        line = f"{name}=config.openai.yaml"
    elif name == "LLM_BUDGET_EVAL_USD":
        line = f"{name}=0.5"  # trần cho một lần chạy CI
    print(line)
