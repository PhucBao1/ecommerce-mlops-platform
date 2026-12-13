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
| `svc-<service>` | confidential, service account | Gọi service-to-service (client credentials) |

Vai trò realm: `buyer`, `seller`, `ops`, `admin`. `seller_id` là thuộc tính user → mapper đưa vào token.
Client scope cho agent (optional, phải xin qua `scope`): `cart:write`, `checkout:request`, `order:read`, `catalog:read`, `seller:inventory:write`, `seller:price:write`, `warehouse:read`.
Realm export ở `deploy/idp/realm-ecom.json`, import khi khởi động; tài khoản mẫu chỉ có trong file dev.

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
  API->>ID: GET /v1/delegations/active?user=sub&agent=azp (cache 30 s)
  ID-->>API: mode=2, limits
  API-->>AG: 200 hoặc 403 DELEGATION_MODE
```
- **Ai là actor:** claim `azp` (client được cấp token). `azp` ∈ {`agent-*`} → `actor.type=agent`, `actor.id=azp`, `actor.on_behalf_of=sub`. Không phụ thuộc feature preview.
- **Chế độ và hạn mức:** không nằm trong token mà trong bảng `delegations` của `identity`; API nghiệp vụ hỏi identity (qua `ecom_common.auth`, có cache ngắn). Thu hồi có hiệu lực trong ≤ 30 giây thay vì chờ token hết hạn.
- **Phạm vi:** client scope + `audience` một service mỗi lần đổi → token bị lộ chỉ dùng được cho một service, một nhóm thao tác.
- **Điều kiện tiên quyết:** token của user phải có `agent-buyer` trong audience (Keycloak yêu cầu requester nằm trong audience của subject token) → mapper "audience" trên client `storefront`.

### 4.4 Service `identity`
| API | Mô tả |
|---|---|
| `GET /v1/users/me` | Hồ sơ (tên, email từ token + dữ liệu thêm) |
| `PATCH /v1/users/me` | Sửa hồ sơ, địa chỉ |
| `GET/PUT /v1/users/me/consents` | Đồng ý theo mục đích (DATA_PRIVACY mục 2) |
| `POST /v1/users/me/delegations` | Tạo ủy quyền: `agent`, `mode` (1–4), `limits{max_order_cents, max_total_cents}`, `expires_at` |
| `GET /v1/users/me/delegations`, `DELETE /v1/users/me/delegations/{id}` | Xem, thu hồi |
| `GET /v1/delegations/active?user=&agent=` | Chỉ service account gọi; trả chế độ đang hiệu lực |
| `DELETE /v1/users/me` | Xóa tài khoản → event `identity.user.deleted.v1` (lát 4) |

Mandate (mở/đóng) cũng nằm ở identity — xem [delegation-and-mandates](delegation-and-mandates.md).

Bảng `delegations`: `id, user_id, agent_client, mode, max_order_cents, max_total_cents, spent_cents, expires_at, revoked_at, created_at`. Mode 4 trừ `spent_cents` trong cùng transaction với xác nhận đơn (cart-order gọi `POST /v1/delegations/{id}:consume` có `Idempotency-Key`).

### 4.5 `ecom_common.auth` (FastAPI)
- Xác minh chữ ký bằng JWKS (cache, tự làm mới khi gặp `kid` lạ), kiểm `iss`, `aud`, `exp`.
- Dependency: `current_principal()` → `{user_id, roles, seller_id, actor{type,id,on_behalf_of}, scopes}`; `require_role(...)`, `require_scope(...)`, `require_delegation(min_mode)`.
- Bỏ `customer_id` khỏi body mọi endpoint của `agent_api` (giữ tạm alias đọc từ token cho client cũ trong lát 0).

### 4.6 Agent chạy nền (mode 4, mua lặp lại)
Token đổi được hết hạn cùng token của user và không dùng offline session → **agent không hành động khi user không đăng nhập** ở lát 2. Mua định kỳ (persona P2) nằm ở **backlog, chưa xếp lát** (chưa có design doc), phương án dự kiến: job dùng service account + kiểm delegation mode 4 ở identity (*chưa thiết kế*).

## 5. ML/AI (lớp 3)
Không có. Eval agent (EVAL_PLAN) dùng user test và token thật qua Keycloak để kiểm cả lớp phân quyền.

## 6. Vận hành (lớp 4)
- Keycloak dùng `keycloak_db` trên Postgres app; healthcheck; theo đo trong ADR-0005, RAM idle ~0,5 GiB.
- Issuer phải giống nhau từ trình duyệt và từ container (`http://auth.localhost/realms/ecom`): cấu hình hostname của Keycloak + alias DNS `auth.localhost` trong network compose trỏ tới Traefik. Đây là lỗi phổ biến khi chạy Auth.js với Keycloak trong Docker (một repo cộng đồng tái hiện lỗi này: [benmarte/authjs-docker](https://github.com/benmarte/authjs-docker) 📙).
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
