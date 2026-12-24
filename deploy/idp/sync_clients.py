#!/usr/bin/env python3
"""Đưa client trong realm-ecom.json vào Keycloak đang chạy (`make idp-sync`).

`--import-realm` bỏ qua realm đã có, nên thêm client/audience vào file không tự áp dụng. Script gọi
partialImport của Admin API, ghi đè client cùng tên; user, vai trò và phần còn lại của realm giữ nguyên.
Chạy lại được. Đọc secret từ file env; không in giá trị.
"""

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

REALM_FILE = Path(__file__).with_name("realm-ecom.json")


def read_env(path: Path) -> dict[str, str]:
    lines = (line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines()
             if re.match(r"^[A-Z0-9_]+=", line))
    return {k: v.strip().strip('"') for k, v in lines}


def call(url: str, data: bytes, headers: dict[str, str]) -> dict:
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    env = read_env(args.env_file)
    base = f"http://auth.{env.get('DOMAIN') or 'localhost'}"

    def fill(match: re.Match) -> str:
        if not env.get(match[1]):
            raise SystemExit(f"Thiếu {match[1]} trong {args.env_file}")
        return json.dumps(env[match[1]])[1:-1]

    clients = json.loads(re.sub(r"\$\{(KC_[A-Z_]+)\}", fill,
                                json.dumps(json.loads(REALM_FILE.read_text(encoding="utf-8"))["clients"])))
    token = call(f"{base}/realms/master/protocol/openid-connect/token", urllib.parse.urlencode({
        "grant_type": "password", "client_id": "admin-cli",
        "username": env.get("KEYCLOAK_ADMIN_USER") or "admin", "password": env["KEYCLOAK_ADMIN_PASSWORD"],
    }).encode(), {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]
    result = call(f"{base}/admin/realms/ecom/partialImport",
                  json.dumps({"ifResourceExists": "OVERWRITE", "clients": clients}).encode(),
                  {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    print({k: result.get(k) for k in ("added", "overwritten", "skipped")})


if __name__ == "__main__":
    main()
