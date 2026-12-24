# identity

Hồ sơ người dùng (lát 0); ủy quyền cho agent, mandate, sổ địa chỉ, đồng ý theo mục đích (lát 2).
Thiết kế: [identity-and-auth mục 4.4](../../docs/design/identity-and-auth.md) · OpenAPI: [identity.json](../../docs/reference/openapi/identity.json).

## API
| Đường dẫn | Ghi chú |
|---|---|
| `GET /v1/users/me` | Hồ sơ của người giữ token; tạo dòng `users` ở lần gọi đầu |
| `PATCH /v1/users/me` | Sửa `display_name`, `phone`, `locale`; trường lạ (kể cả `user_id`) → 400 |
| `/v1/internal/users/{id}/contact` | Email người nhận, chỉ notification gọi được |
| `/v1/users/me/delegations`, `/v1/delegations/active` | Chế độ khách cho agent; service nghiệp vụ hỏi qua `ecom_common.delegation` |
| `/v1/mandates/...`, `/v1/users/me/mandates` | Bằng chứng khách đã đồng ý ([delegation-and-mandates](../../docs/design/delegation-and-mandates.md)) |
| `/v1/users/me/addresses`, `/v1/users/me/consents` | Agent không đọc được địa chỉ |
| `/health`, `/ready` (kiểm DB), `/metrics` | `/metrics` không ra ngoài Traefik |

Danh tính chỉ lấy từ JWT (`sub`); token phải có `aud identity` và là token của user (agent/service → 403), trừ vài endpoint đọc cho agent có scope và endpoint nội bộ cho `svc-cart-order`.
Tên, email, username đọc từ token, không lưu vào DB.

## Chạy
```bash
make up PROFILES="obs"      # core có postgres-app, keycloak, identity-migrate, identity
TOKEN=$(curl -s http://auth.localhost/realms/ecom/protocol/openid-connect/token \
  -d grant_type=password -d client_id=dev-cli -d username=buyer1 \
  -d password="$KC_DEV_USER_PASSWORD" | jq -r .access_token)
curl -H "Authorization: Bearer $TOKEN" http://api.localhost/identity/v1/users/me
```
Env: `IDENTITY_DATABASE_URL`, `OIDC_ISSUER`, `OIDC_AUDIENCE=identity`, `MANDATE_SECRET`, `OTEL_EXPORTER_OTLP_ENDPOINT`.

## Migration
Alembic (`alembic.ini`, `migrations/`). Compose chạy job `identity-migrate` (`alembic upgrade head`) trước service.
Thêm revision: `cd services/identity && alembic revision -m "..."` rồi viết tay `upgrade`/`downgrade`.

## Test
```bash
uv run pytest services/identity/tests   # Testcontainers Postgres; không có Docker thì skip
```
