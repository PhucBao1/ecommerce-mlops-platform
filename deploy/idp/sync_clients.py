#!/usr/bin/env python3
"""Đưa client và scope trong realm-ecom.json vào Keycloak đang chạy (`make idp-sync`).

`--import-realm` bỏ qua realm đã có, nên thêm client/audience vào file không tự áp dụng. Script gọi
Admin API: tạo scope còn thiếu, rồi partialImport ghi đè client cùng tên; tài khoản người bán mẫu được tạo nếu thiếu; user khác và phần còn lại của realm giữ nguyên.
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


def call(url: str, data: bytes | None, headers: dict[str, str], method: str | None = None) -> dict | list:
    request = urllib.request.Request(url, data=data, headers=headers, method=method or ("GET" if data is None else "POST"))
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()  # tạo scope trả 201 không có nội dung
    return json.loads(body) if body else {}


def grant_roles(admin: str, headers: dict, user_id: str, wanted: dict[str, list[str]]) -> None:
    """Cấp vai trò cho service account; vai trò đã có thì Keycloak bỏ qua."""
    for client_id, names in wanted.items():
        owner = call(f"{admin}/clients?clientId={client_id}", None, headers)[0]["id"]
        found = [call(f"{admin}/clients/{owner}/roles/{name}", None, headers) for name in names]
        call(f"{admin}/users/{user_id}/role-mappings/clients/{owner}", json.dumps(found).encode(), headers)


def sync_sellers(admin: str, headers: dict, users: list[dict]) -> None:
    """Tạo tài khoản người bán còn thiếu, gắn đúng `seller_id`. Không ghi đè cả user: `sub` đổi thì mất đơn cũ."""
    for user in users:
        found = call(f"{admin}/users?exact=true&username={user['username']}", None, headers)
        if not found:
            call(f"{admin}/partialImport", json.dumps({"ifResourceExists": "SKIP", "users": [user]}).encode(), headers)
        elif found[0].get("attributes", {}).get("seller_id") != user["attributes"]["seller_id"]:
            body = found[0] | {"attributes": found[0].get("attributes", {}) | user["attributes"]}
            call(f"{admin}/users/{found[0]['id']}", json.dumps(body).encode(), headers, method="PUT")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--simulated-users", type=int, default=0, help="tạo thêm tài khoản sim-0001… cho simulator")
    args = parser.parse_args()
    env = read_env(args.env_file)
    base = f"http://auth.{env.get('DOMAIN') or 'localhost'}"

    def fill(match: re.Match) -> str:
        if not env.get(match[1]):
            raise SystemExit(f"Thiếu {match[1]} trong {args.env_file}")
        return json.dumps(env[match[1]])[1:-1]

    realm = json.loads(REALM_FILE.read_text(encoding="utf-8"))
    clients, sellers = (json.loads(re.sub(r"\$\{(KC_[A-Z_]+)\}", fill, json.dumps(part))) for part in (
        realm["clients"], [u for u in realm["users"] if "seller_id" in u.get("attributes", {})]))
    token = call(f"{base}/realms/master/protocol/openid-connect/token", urllib.parse.urlencode({
        "grant_type": "password", "client_id": "admin-cli",
        "username": env.get("KEYCLOAK_ADMIN_USER") or "admin", "password": env["KEYCLOAK_ADMIN_PASSWORD"],
    }).encode(), {"Content-Type": "application/x-www-form-urlencoded"})["access_token"]
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    admin = f"{base}/admin/realms/ecom"
    # partialImport không nhận clientScopes; client trỏ tới scope chưa có thì bị bỏ qua lặng lẽ
    existing = {s["name"] for s in call(f"{admin}/client-scopes", None, headers)}
    missing = [s for s in realm["clientScopes"] if s["name"] not in existing]
    for scope in missing:
        call(f"{admin}/client-scopes", json.dumps(scope).encode(), headers)
    print({"scopes_added": [s["name"] for s in missing]})
    result = call(f"{admin}/partialImport",
                  json.dumps({"ifResourceExists": "OVERWRITE", "clients": clients}).encode(), headers)
    # partialImport không tạo user service account, client_credentials sẽ nhận 401;
    # đọc service-account-user thì Keycloak tạo nếu thiếu
    roles = {u["serviceAccountClientId"]: u["clientRoles"] for u in realm["users"] if "serviceAccountClientId" in u}
    enabled = {c["clientId"] for c in clients if c.get("serviceAccountsEnabled")}
    for client in call(f"{admin}/clients?max=1000", None, headers):
        if client["clientId"] in enabled:
            account = call(f"{admin}/clients/{client['id']}/service-account-user", None, headers)
            grant_roles(admin, headers, account["id"], roles.get(client["clientId"], {}))
    print({k: result.get(k) for k in ("added", "overwritten", "skipped")})
    sync_sellers(admin, headers, sellers)
    print({"sellers": len(sellers)})
    if args.simulated_users:
        # Chỉ client `simulator` cấp token cho chúng với `sub` = tên tài khoản, nên event nhận ra được là mô phỏng
        password = {"type": "password", "value": env["SIMULATOR_USER_PASSWORD"], "temporary": False}
        users = [{"username": f"sim-{i:04d}", "enabled": True, "emailVerified": True, "firstName": "Khách", "lastName": f"mô phỏng {i}",
                  "email": f"sim-{i:04d}@example.test", "credentials": [password]} for i in range(1, args.simulated_users + 1)]
        result = call(f"{admin}/partialImport",
                      json.dumps({"ifResourceExists": "OVERWRITE", "users": users}).encode(), headers)
        print({"simulated_users": args.simulated_users, "added": result.get("added"), "overwritten": result.get("overwritten")})


if __name__ == "__main__":
    main()
