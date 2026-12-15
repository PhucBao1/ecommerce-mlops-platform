# frontend

pnpm workspace + Turborepo (ADR-0010): 3 app Next.js 16 và gói dùng chung.
Thiết kế: [frontend-foundation](../docs/design/frontend-foundation.md) · đăng nhập: [ADR-0011](../docs/architecture/adr/0011-frontend-auth-library.md).

| Thư mục | Nội dung |
|---|---|
| `apps/storefront` | `shop.localhost` — trang chủ + AgentPanel, `/account` (hồ sơ, sửa qua `PATCH /api/me`) |
| `apps/seller` | `seller.localhost` — cần vai trò `seller` |
| `apps/ops` | `ops.localhost` — cần `ops` hoặc `admin` |
| `packages/auth` | Bọc next-auth v4 + Keycloak: phiên, làm mới token, `proxy.ts` chặn vai trò, `withAuth`, đăng xuất |
| `packages/ui` | Token thiết kế (Tailwind 4), `AppHeader`, `Forbidden`, `AgentPanel` |
| `packages/api-client` | Client TS sinh từ `docs/reference/openapi/*.json` |
| `packages/config` | tsconfig, ESLint dùng chung |
| `packages/tracking` | `track()` kiểu chặt theo schema `track.*`, gom lô + `sendBeacon`, `PageViewTracker`; gửi `/api/track` của app |
| `packages/telemetry` | `registerTelemetry` cho `instrumentation.ts` (OTel → Jaeger, chỉ lan truyền `traceparent` tới service nội bộ), `withTraceIdHeader` |

Trình duyệt không bao giờ giữ access token: mọi lời gọi API đi qua route handler cùng origin (BFF), token nằm trong cookie phiên HTTP-only đã mã hóa.

## Chạy bằng compose (khuyên dùng)
```bash
make up PROFILES="frontend"               # thêm "ai agent llm-local" để AgentPanel trả lời
```
Cần trong `.env`: `NEXTAUTH_SECRET_{STOREFRONT,SELLER,OPS}` (`openssl rand -base64 32`), `KC_CLIENT_SECRET_*`.
Tài khoản dev: `buyer1`, `seller1`, `ops1`, `admin1` (mật khẩu `KC_DEV_USER_PASSWORD`).

## Chạy `pnpm dev` trên máy
Keycloak và identity vẫn chạy bằng compose (core); app chạy ngoài Docker:
```bash
corepack enable
pnpm install
cp apps/storefront/.env.example apps/storefront/.env.local   # sửa secret; tương tự seller, ops
pnpm dev                                                      # 3000 / 3001 / 3002
```
Redirect URI `http://localhost:300{0,1,2}/*` đã có trong realm.

## Kiểm
```bash
pnpm turbo run lint typecheck test build
pnpm gen:api     # sau khi đổi OpenAPI; CI fail nếu quên
```
