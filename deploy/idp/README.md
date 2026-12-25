# Keycloak — realm `ecom`

Thiết kế: [identity-and-auth](../../docs/design/identity-and-auth.md) · quyết định: [ADR-0005](../../docs/architecture/adr/0005-identity-provider-keycloak.md).

- Issuer: `http://auth.localhost/realms/ecom` (giống nhau từ trình duyệt và từ container — Traefik có alias `auth.localhost` trong network `ecom`).
- Admin console: `http://auth.localhost/admin`, tài khoản `KEYCLOAK_ADMIN_USER` / `KEYCLOAK_ADMIN_PASSWORD` trong `.env`.
- `realm-ecom.json` được import khi Keycloak khởi động **lần đầu**; realm đã có trong `keycloak_db` thì bỏ qua. Thêm/sửa **client** trong file này rồi chạy `make idp-sync` (ghi đè client cùng tên; user giữ nguyên, chỉ thêm tài khoản người bán còn thiếu và gắn lại `seller_id`). Sửa phần khác của realm: đổi trong admin console, hoặc xoá realm rồi khởi động lại.
- Secret client và mật khẩu user mẫu là placeholder `${KC_...}`, lấy từ env lúc import (`.env.example` mục KEYCLOAK).

## User mẫu (chỉ dev)
Mật khẩu chung: `KC_DEV_USER_PASSWORD`.

| User | Vai trò | Ghi chú |
|---|---|---|
| `buyer1` | buyer | |
| `seller1` | buyer, seller | shop UGREEN |
| `seller2` | buyer, seller | shop OXO |
| `seller3` | buyer, seller | shop JETech |
| `ops1` | buyer, ops | |
| `admin1` | buyer, ops, admin | |

User tự đăng ký trên trang Keycloak có vai trò `buyer`.

## Lấy token và đổi token cho agent (thử tay)
```bash
set -a; . ./.env; set +a
B=http://auth.localhost/realms/ecom/protocol/openid-connect/token
# Token user qua client dev-cli (chỉ realm dev có client này)
UT=$(curl -s -d client_id=dev-cli -d grant_type=password -d username=buyer1 -d password=$KC_DEV_USER_PASSWORD $B | jq -r .access_token)
# agent-buyer đổi lấy token hẹp cho cart-order
curl -s -u agent-buyer:$KC_CLIENT_SECRET_AGENT_BUYER $B \
  -d grant_type=urn:ietf:params:oauth:grant-type:token-exchange \
  -d subject_token=$UT -d subject_token_type=urn:ietf:params:oauth:token-type:access_token \
  -d audience=cart-order -d scope=cart:write | jq -r .access_token | cut -d. -f2 | base64 -d 2>/dev/null
```
Test tự động: `packages/ecom_common/tests/test_auth_keycloak.py` (skip khi không có Keycloak).
