# Design doc: identity-and-auth

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 0 (nền), 2 (ủy quyền cho agent) · Service: identity, Keycloak
Liên quan: [PRD lát 0](../product/prd/slice-0.md), [ADR-0005](../architecture/adr/0005-identity-provider-keycloak.md), [ADR-0011](../architecture/adr/0011-frontend-auth-library.md), [API_GUIDELINES mục 6](../architecture/API_GUIDELINES.md), [THREAT_MODEL_agent](../security/THREAT_MODEL_agent.md), [THREAT_MODEL_checkout](../security/THREAT_MODEL_checkout.md), [DATA_PRIVACY](../security/DATA_PRIVACY.md)

## 1. Bối cảnh và phạm vi
- Lỗ hổng lớn nhất hiện tại: `agent_api` nhận `customer_id` trong body; chỉ có `ADMIN_API_KEY` dùng chung và rate limit theo IP.
- Cần: đăng nhập cho 3 app, vai trò, service account, và **token cho agent hành động thay user trong phạm vi hẹp**.
- Doc này kiểm chứng rủi ro R3 (ARCHITECTURE_V2 mục 24): Keycloak có làm được token cho agent không.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** đăng nhập OIDC; FastAPI xác minh JWT; RBAC 4 vai trò; agent có token riêng, phạm vi hẹp, và API phân biệt được "user tự làm" với "agent làm thay".
- **Không phải:** đăng nhập mạng xã hội, MFA, SSO doanh nghiệp (sau).

## 3. Sản phẩm (lớp 1)
- Đăng nhập/đăng ký trên trang Keycloak (theme tiếng Việt cơ bản).
- Trang "Ủy quyền cho agent" (lát 2): chọn chế độ 1–4, hạn mức, thời hạn, thu hồi.
- Metric: tỉ lệ đăng ký hoàn tất; số ủy quyền đang hiệu lực theo chế độ.

## 4. Kỹ thuật (lớp 2)

### 4.1 Kết quả kiểm chứng token exchange (đọc tài liệu chính thức)
Theo [Keycloak — Configuring and using token exchange](https://www.keycloak.org/securing-apps/token-exchange) 📗:
- **Standard token exchange (V2)** được hỗ trợ đầy đủ và bật mặc định từ 26.2; bản V1 cũ là preview, đã deprecated.
- V2 chỉ đổi token nội bộ → nội bộ trong cùng realm. Client yêu cầu phải là **confidential client** và bật công tắc "Standard token exchange".
- `audience` dùng để **thu hẹp** (không thêm audience mới); `scope` thêm optional client scope. Muốn chặn mở rộng scope thì dùng executor `downscope-assertion-grant-enforcer`.
- **V2 không thêm claim `act`**; luồng ủy quyền có `act` chỉ là preview và cần bật thêm feature flag. Mạo danh (impersonation) chưa có.
- Token sau khi đổi hết hạn cùng token gốc (khuyên giữ như vậy); exchange không tạo session mới; refresh token chỉ cấp khi yêu cầu rõ và không dùng được cho offline session.

**Hệ quả với thiết kế cũ:** API_GUIDELINES và ARCHITECTURE_V2 giả định token agent có claim `act`, `delegation_id`, `mode`. Không dùng feature preview → **đổi thiết kế** (4.3).

### 4.2 Realm và client
| Client | Loại | Dùng cho |
|---|---|---|
| `storefront`, `seller`, `ops` | confidential (BFF Next.js giữ secret phía server) | Authorization Code + PKCE |
| `agent-buyer`, `agent-seller`, `agent-data` | confidential, bật Standard token exchange | Đổi token user → token cho agent |
| `svc-<service>` | confidential, service account | Gọi service-to-service (client credentials) — thêm cùng service tương ứng |
| `cart-order`, `catalog`, `review`, `recommendation`, `warehouse` | không cấp token | Chỉ làm audience cho scope nghiệp vụ |
| `dev-cli` | public, password grant | **Chỉ realm dev**: script và test tích hợp lấy token user; realm production không có |

Vai trò realm: `buyer`, `seller`, `ops`, `admin`. `seller_id` là thuộc tính user → mapper đưa vào token.
Client scope cho agent (optional, phải xin qua `scope`). Mỗi scope có mapper audience tới service sở hữu nó — Keycloak chỉ cho `audience=X` khi một scope được xin trỏ tới X:

| Scope | Audience | Client agent được xin |
|---|---|---|
| `cart:read`, `cart:write`, `checkout:request`, `order:read`, `order:cancel` | `cart-order` | `agent-buyer` (`order:read` cả `agent-seller`) |
| `delegation:read`, `mandate:propose` | `identity` | `agent-buyer` |
| `recommendation:read` | `recommendation` | `agent-buyer` |
| `catalog:read` | `catalog` | `agent-buyer`, `agent-seller` |
| `seller:catalog:write`, `seller:price:write` | `catalog` | `agent-seller` |
| `seller:inventory:write`, `seller:promotion:write` | `cart-order` | `agent-seller` (bảng endpoint ở [seller-center](seller-center.md) 4.1) |
| `warehouse:read` | `warehouse` | `agent-data` |

Client agent chỉ có scope mặc định `basic`, `roles`, `ecom-claims` → token đổi ra không mang scope nào ngoài scope đã xin. `ecom-claims` chứa mapper `seller_id` (thuộc tính user khai trong user profile, chỉ admin sửa).

Realm ở `deploy/idp/realm-ecom.json`, import khi Keycloak khởi động lần đầu (`--import-realm`; realm đã có thì bỏ qua). Secret client và mật khẩu user mẫu là placeholder `${KC_...}` lấy từ env, không nằm trong git. User mẫu (chỉ dev): `buyer1`, `seller1` (`seller_id=s-0001`), `ops1`, `admin1`. User tự đăng ký có vai trò `buyer` (qua `default-roles-ecom`).
File được sinh một lần từ export mặc định của Keycloak 26.4 rồi sửa tay: phải khai đủ client scope có sẵn (`basic`, `profile`, `roles`…) vì khi file có `clientScopes`, Keycloak không tự tạo scope mặc định — thiếu `basic` thì token không có `sub`.

### 4.3 Token cho agent — thiết kế không cần claim `act`
```mermaid
sequenceDiagram
  participant UI as Storefront BFF
  participant AG as agent (client agent-buyer)
  participant KC as Keycloak
  participant ID as identity
  participant API as cart-order
  UI->>AG: chat + access token của user (aud gồm agent-buyer)
  AG->>KC: token exchange (subject_token, audience=cart-order, scope=cart:write)
  KC-->>AG: token mới: sub=user, azp=agent-buyer, scope hẹp
  AG->>API: POST /v1/carts/me/items (Bearer token mới)
  API->>ID: GET /v1/delegations/active?user=sub&agent=azp (cache 5 s)
  ID-->>API: mode=2, limits
  API-->>AG: 200 hoặc 403 DELEGATION_MODE
```
- **Ai là actor:** claim `azp` (client được cấp token). `azp` ∈ {`agent-*`} → `actor.type=agent`, `actor.id=azp`, `actor.on_behalf_of=sub`. Không phụ thuộc feature preview.
- **Chế độ và hạn mức:** không nằm trong token mà trong bảng `delegations` của `identity`; API nghiệp vụ hỏi identity (qua `ecom_common.delegation`, có cache ngắn). Thu hồi có hiệu lực trong khoảng 5 giây (đặt đơn hỏi thẳng, không cache) thay vì chờ token hết hạn.
- **Phạm vi:** client scope + `audience` một service mỗi lần đổi → token bị lộ chỉ dùng được cho một service, một nhóm thao tác.
- **Điều kiện tiên quyết:** token của user phải có `agent-buyer` trong audience (Keycloak yêu cầu requester nằm trong audience của subject token) → mapper "audience" trên client `storefront`.

### 4.4 Service `identity`
| API | Mô tả |
|---|---|
| `GET /v1/users/me` | Hồ sơ (tên, email từ token + dữ liệu thêm) — **đã làm (lát 0)** |
| `PATCH /v1/users/me` | Sửa hồ sơ — **đã làm (lát 0)**: `display_name`, `phone`, `locale`, `personalization` (lát 1); địa chỉ nằm trong đơn hàng |
| `GET/PUT /v1/users/me/consents` | Đồng ý theo mục đích (DATA_PRIVACY mục 2): `agent_memory`, mặc định chưa đồng ý. `personalization` vẫn nằm trong hồ sơ (lát 1). Agent đọc được, không sửa được |
| `GET/POST /v1/users/me/addresses`, `POST …/{id}:make_default`, `DELETE …/{id}` | Sổ địa chỉ, tối đa 10, địa chỉ đầu tiên là mặc định. **Token agent bị từ chối** |
| `GET /v1/internal/users/{user_id}/addresses/{id}` | Chỉ `svc-cart-order`: lấy địa chỉ lúc tạo đơn từ mandate |
| `POST /v1/users/me/delegations` | Chọn chế độ: `mode` (1–4), chế độ 4 thêm `max_order_cents`, `max_total_cents`, `expires_in_hours`. Thay hẳn ủy quyền cũ, mandate của nó thành `REVOKED` |
| `GET /v1/users/me/delegations`, `DELETE /v1/users/me/delegations/{id}` | Xem (agent chỉ thấy của chính nó, cần scope `delegation:read`), thu hồi (chỉ khách) |
| `GET /v1/internal/users/{id}/contact` | Chỉ `svc-notification`; đọc email đã xác minh từ Keycloak bằng `svc-identity` (quyền `view-users`), không lưu |
| `GET /v1/delegations/active?user=&agent=` | Chỉ `svc-cart-order`; trả chế độ đang hiệu lực, không có ủy quyền thì trả 1 |
| `DELETE /v1/users/me` | Xóa tài khoản → event `identity.user.deleted.v1` (lát 4) |

**Đã cài (lát 0)** — `services/identity/` ([README](../../services/identity/README.md), OpenAPI [identity.json](../reference/openapi/identity.json)):
- FastAPI + SQLAlchemy 2 (psycopg 3), DB `identity_db` trên `postgres-app` (ADR-0008); migration Alembic chạy bằng job `identity-migrate` (compose `service_completed_successfully`) trước service.
- Bảng `users`: `user_id` (= `sub`), `display_name`, `phone`, `locale` (`vi`/`en`), `personalization` (mặc định bật), `created_at`, `updated_at`. Tên/email/username **không lưu** — lấy từ token mỗi lần (Keycloak là nguồn). Dòng tạo lúc gọi lần đầu (`INSERT … ON CONFLICT DO NOTHING`, an toàn khi gọi song song).
- `/me` chỉ nhận token của chính user (`require_user_actor` → 403 `USER_TOKEN_REQUIRED` với token agent/service). `PATCH` dùng `extra="forbid"`: gửi `user_id` → 400. `null` xóa `display_name`/`phone`.
- Keycloak: resource client `identity`, mapper `aud identity` trên `storefront`, `seller`, `ops`, `dev-cli`; resource client `tracking-ingest` + mapper `aud tracking-ingest` trên `storefront`, `seller`, `ops` (US-0.9). DB Keycloak có sẵn từ trước thì realm không import lại — chạy `make idp-sync` để thêm scope và client còn thiếu, không mất user.
- Route `api.localhost/identity/...` (Traefik cắt prefix); `/metrics` chặn ở Traefik, Prometheus scrape nội bộ `identity:8000`.
- Đã làm ở lát 2: consents, sổ địa chỉ, delegations, mandates, `require_delegation`. Còn lại: xóa tài khoản (lát 4).

Mandate (mở/đóng) cũng nằm ở identity — xem [delegation-and-mandates](delegation-and-mandates.md).

Bảng `delegations`: `id, user_id, agent_client, mode, max_order_cents, max_total_cents, spent_cents, expires_at, revoked_at, created_at`. Mỗi khách chỉ có một dòng chưa thu hồi cho mỗi agent (unique index). `spent_cents` tăng ngay trong transaction của `:authorize` và giảm lại khi `:release`, nên hai đơn song song không vượt được trần. Thời hạn mặc định: chế độ 4 là 24 giờ (tối đa 7 ngày), chế độ 1–3 là 90 ngày.

### 4.5 `ecom_common.auth` (FastAPI)
- Xác minh chữ ký bằng JWKS (cache, tự làm mới khi gặp `kid` lạ), kiểm `iss`, `aud`, `exp`.
- Dependency: `current_principal()` → `{user_id, roles, seller_id, actor{type,id,on_behalf_of}, scopes}`; `require_role(...)`, `require_scope(...)`, `require_delegation(min_mode)`.
- Bỏ `customer_id` khỏi body mọi endpoint của `agent_api` (giữ tạm alias đọc từ token cho client cũ trong lát 0). **Đã làm:** `/chat/stream`, `/feedback` dùng `current_principal` (`OIDC_AUDIENCE=agent-buyer`); `customer_id` trong body vẫn nhận nhưng bỏ qua; `/search` công khai; `/admin/*` vẫn dùng `ADMIN_API_KEY` (webhook, Airflow gọi) tới khi có client `svc-*`. Streamlit demo và loadtest lấy token qua `dev-cli`.
- Đã cài (lát 0), extra `ecom-common[auth]` (`pyjwt[crypto]`, `fastapi`):
  - Env: `OIDC_ISSUER` (mặc định `http://auth.localhost/realms/ecom`), `OIDC_AUDIENCE` (bắt buộc — client id của chính service), `OIDC_JWKS_URL` (mặc định `<issuer>/protocol/openid-connect/certs`), `OIDC_LEEWAY_SECONDS` (30).
  - Chỉ nhận RS256; bắt buộc có `exp`, `iat`, `iss`, `aud`, `sub`. Thiếu token → 401 `UNAUTHENTICATED`; token sai → 401 `INVALID_TOKEN`; không tải được JWKS → **503** (lỗi phía mình, không đổ cho client).
  - Actor theo `azp`: `agent-*` → agent làm thay `sub`; `svc-*` → service; còn lại → user.
  - `require_scope` chỉ áp cho token agent: token của app (user tự làm) không mang scope nghiệp vụ, user được giới hạn bằng `require_role`.
  - `require_user_actor` (thêm cùng service `identity`): chỉ nhận actor `user` — endpoint "của chính tôi" không cho agent/service gọi thay. `Principal` mang thêm `email`, `name`, `username` từ token (`repr=False`, không log).
  - `install_auth_error_handler(app)` trả 401/403 dạng problem details (API_GUIDELINES mục 4).
  - `require_delegation(min_mode, fresh=False)` nằm ở `ecom_common.delegation`: chỉ kiểm token agent; `fresh=True` bỏ cache. Identity không trả lời được → 503 `DELEGATION_UNAVAILABLE`, không cho làm.

### 4.6 Agent chạy nền (mode 4, mua lặp lại)
Token đổi được hết hạn cùng token của user và không dùng offline session → **agent không hành động khi user không đăng nhập** ở lát 2. Mua định kỳ (persona P2) nằm ở **backlog, chưa xếp lát** (chưa có design doc), phương án dự kiến: job dùng service account + kiểm delegation mode 4 ở identity (*chưa thiết kế*).

## 5. ML/AI (lớp 3)
Không có. Eval agent (EVAL_PLAN) dùng user test và token thật qua Keycloak để kiểm cả lớp phân quyền.

## 6. Vận hành (lớp 4)
- Keycloak 26.4.2 trong `core.yml`, chế độ `start` (không phải `start-dev`), dùng `keycloak_db` trên Postgres app. Healthcheck `/health/ready` ở cổng quản trị 9000 (không qua Traefik). Đo thật: healthy sau ~30 s, RAM ~600 MiB.
- Admin console `auth.localhost/admin` có đăng nhập riêng của Keycloak (tài khoản bootstrap `KEYCLOAK_ADMIN_USER/PASSWORD`); admin API không token → 401 (US-0.2 AC2).
- Issuer phải giống nhau từ trình duyệt và từ container (`http://auth.localhost/realms/ecom`): cấu hình hostname của Keycloak (`KC_HOSTNAME=http://auth.<DOMAIN>`) + alias DNS `auth.<DOMAIN>` gắn vào Traefik trong network `ecom` (đã làm, kiểm bằng Python trong container; curl không dùng được để kiểm vì tự trỏ `*.localhost` về 127.0.0.1). Đây là lỗi phổ biến khi chạy Auth.js với Keycloak trong Docker (một repo cộng đồng tái hiện lỗi này: [benmarte/authjs-docker](https://github.com/benmarte/authjs-docker) 📙).
- Runbook mới: RB-08 "Đăng nhập lỗi / JWKS không lấy được".

## 7. Bảo mật và quyền riêng tư
| Đe dọa | Biện pháp ở doc này |
|---|---|
| C1 giả danh user | Danh tính chỉ từ `sub` của JWT đã xác minh |
| C9 leo quyền buyer → seller | `require_role` + `seller_id` từ token |
| A2 agent vượt phạm vi | Scope hẹp + audience một service + kiểm delegation ở server |
| A3 agent tự duyệt | Endpoint duyệt (`/v1/agent-actions/{id}:approve`) từ chối mọi token có `azp` là agent |
| Lộ token agent | Audience hẹp, hết hạn cùng token user |

## 8. Phương án đã cân nhắc
- Bật preview delegation của Keycloak để có claim `act`: loại — preview, cần feature flag và FGAP V2, có thể đổi.
- Identity tự ký JWT riêng cho agent: loại — thêm một bộ khóa phải quản lý, API phải tin hai issuer.
- Đưa `mode` vào token qua mapper tùy chỉnh: loại — thu hồi không có hiệu lực tới khi token hết hạn.

## 9. Câu hỏi mở
- Thời gian sống access token: đề xuất 5 phút cho user, BFF làm mới bằng refresh token.
- Theme đăng nhập tiếng Việt: dùng theme mặc định + bản dịch của Keycloak hay tự làm?

## 10. Nguồn
[Keycloak — Configuring and using token exchange](https://www.keycloak.org/securing-apps/token-exchange) 📗 · [Keycloak blog — Standard Token Exchange in 26.2](https://www.keycloak.org/2025/05/standard-token-exchange-kc-26-2) 📘 · [benmarte/authjs-docker](https://github.com/benmarte/authjs-docker) 📙 · Code: `agent_api/main.py`, `security.py`.
