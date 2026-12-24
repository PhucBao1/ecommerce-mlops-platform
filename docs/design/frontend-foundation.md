# Design doc: frontend-foundation

Trạng thái: Implemented (khung lát 0; tracking SDK còn chờ US-0.9) · Ngày: 12/12/2026 · Cập nhật: 14/12/2026 · Lát cắt: 0 · Service: storefront, seller, ops (khung)
Liên quan: [PRD lát 0](../product/prd/slice-0.md), [ADR-0001](../architecture/adr/0001-frontend-nextjs-typescript.md), [ADR-0010](../architecture/adr/0010-frontend-monorepo-pnpm-turborepo.md), [ADR-0011](../architecture/adr/0011-frontend-auth-library.md), [DESIGN_SYSTEM](../ui/DESIGN_SYSTEM.md), [TRACKING_PLAN](../product/TRACKING_PLAN.md), [API_GUIDELINES](../architecture/API_GUIDELINES.md)

## 1. Bối cảnh và phạm vi
Hiện chỉ có Streamlit (`src/serving/streamlit_app/app.py`) gọi thẳng recsys/sentiment. Lát 0 dựng khung 3 app: đăng nhập, layout, gọi API qua BFF, tracking SDK, design system nền, CI. Chưa có trang nghiệp vụ.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** `pnpm dev` chạy 3 app; đăng nhập Keycloak; một trang gọi `GET /v1/users/me` qua BFF; event `track.page.viewed.v1` tới tracking-ingest; khung `AgentPanel` hiển thị stream của agent hiện tại.
- **Không phải:** trang sản phẩm, giỏ, checkout (lát 1); thẻ duyệt hoạt động thật (lát 2).

## 3. Sản phẩm (lớp 1)
- 3 app có header (logo, tìm kiếm placeholder, tài khoản), màu nhấn riêng theo mặt tiền.
- Chặn truy cập: `seller` cần vai trò `seller`, `ops` cần `ops`/`admin`; sai vai trò → trang 403 có hướng dẫn.

## 4. Kỹ thuật (lớp 2)

### 4.1 Cấu trúc
```
frontend/
  apps/storefront  apps/seller  apps/ops      # Next.js App Router, TypeScript strict
  packages/ui            # token + component (DESIGN_SYSTEM)
  packages/api-client    # client TS sinh từ docs/reference/openapi/*.json
  packages/auth          # bọc next-auth (ADR-0011)
  packages/tracking      # SDK gửi event theo TRACKING_PLAN
  packages/telemetry     # OpenTelemetry cho BFF (@vercel/otel), X-Trace-ID
  packages/config        # eslint, tsconfig, tailwind preset
  turbo.json  pnpm-workspace.yaml
```

### 4.2 Mô hình BFF
- Trình duyệt **không bao giờ** giữ access token. Server component và route handler đọc token từ session (cookie mã hóa, HTTP-only) qua `packages/auth`, rồi gọi service nội bộ (`http://catalog:8000`).
- Client component cần dữ liệu → gọi route handler cùng origin (`/api/...`), không gọi thẳng `api.localhost`. → Không cần CORS cho service; CSRF xử lý bằng cookie `SameSite=Lax` + kiểm `Origin` ở route handler ghi dữ liệu.
- Next.js bản mới đổi `middleware.ts` thành `proxy.ts` (theo [LogRocket, 2026](https://blog.logrocket.com/best-auth-library-nextjs-2026/) 📙); chặn route theo vai trò đặt ở đó. **Đã kiểm với Next.js 16.5.1:** `src/proxy.ts` export `proxy` + `config.matcher`, chạy runtime Node; `next build` hiện "ƒ Proxy (Middleware)".

**Đã cài (lát 0)** — `frontend/packages/auth` bọc next-auth 4.24.15 (ADR-0011):
- Phiên là JWE trong cookie `HttpOnly; SameSite=Lax` (Secure khi `NEXTAUTH_URL` là https), tên cookie riêng từng app (`storefront.session-token`…) vì chạy dev trên `localhost:3000/3001/3002` dùng chung host. Cookie lớn (access + refresh + id token) được chia `.0`, `.1` như next-auth.
- `/api/auth/session` chỉ trả `user{name,email}`, `roles`, `sellerId` — không có token (US-0.3 AC2).
- Làm mới token (AC4): `proxy.ts` đọc phiên, còn < 30 giây thì gọi refresh grant, ghi cookie mới vào response **và** vào request để route handler phía sau thấy ngay. Refresh lỗi → xoá phiên, lần sau đăng nhập lại. `getAccessToken()` vẫn tự làm mới (không ghi lại) cho request dài.
- Chặn vai trò (AC3): chưa đăng nhập → `/login?callbackUrl=` (tự chuyển sang Keycloak); sai vai trò → **rewrite** sang `/403` (URL giữ nguyên, status 403, trang gốc không render). Route `/api/*` trả problem+json 401/403.
- Route handler ghi (`withAuth`): bắt buộc header `Origin` khớp `NEXTAUTH_URL` (`CSRF_ORIGIN_MISMATCH`).
- Đăng xuất: form `POST /api/logout` → xoá cookie app → end-session Keycloak (`id_token_hint`, `post_logout_redirect_uri`), nếu không phiên SSO còn và đăng nhập lại tự vào.
- Nút "Đăng ký" gửi `prompt=create` → mở thẳng trang đăng ký Keycloak (realm `registrationAllowed`).
- Trang theo phiên gọi `connection()` → render lúc request; `next build` không cần env/secret.
- **Đã kiểm trên compose (14/12/2026):** AC1 đăng ký `prompt=create` → về `/account` đã đăng nhập, vai trò `buyer`; AC2 `document.cookie` rỗng, localStorage rỗng, `/api/auth/session` không có token; AC3 `buyer1` mở `seller.localhost` → trang 403, không dữ liệu; AC4 sau 5 phút `/api/me` vẫn 200, và ép token còn 5 giây thì proxy trả Set-Cookie phiên mới (access token mới, mảnh cookie cũ bị xoá). Đăng xuất về shop, phiên Keycloak kết thúc. AgentPanel mới kiểm nhánh chưa đăng nhập (401); chưa chạy với agent thật.

### 4.3 API client
- `pnpm gen:api` đọc `docs/reference/openapi/*.json` → sinh type + hàm gọi (công cụ: `openapi-typescript` 7 + `openapi-fetch` 0.17; chọn vì nhẹ, chỉ sinh type, không so sánh thêm).
- CI fail nếu OpenAPI đổi mà client chưa sinh lại (`.github/workflows/ci_frontend.yml`).
- Đã có: `identityClient(baseUrl, token)`. Lỗi từ service: openapi-fetch đọc body vào `error`, BFF chuyển nguyên status + body.

### 4.4 Tracking SDK (`packages/tracking`)
- `track(eventName, props)` kiểm tên thuộc danh sách sinh từ TRACKING_PLAN (kiểu TS union) → sai tên là lỗi biên dịch.
- Gom batch (tối đa 20 event hoặc 5 giây), gửi `POST /api/track` (route handler) → `tracking-ingest`. Dùng `navigator.sendBeacon` khi rời trang.
- `session_id` sinh ở client (cookie 30 phút trượt); `user_id` do BFF gắn từ session, client không tự gửi.
- **Đã cài (US-0.9, 15/12/2026):** danh mục event là interface `TrackEvents` viết tay, test so khớp tên + trường với file `.avsc` trong `ecom_events` (thay cho sinh từ TRACKING_PLAN — schema mới là nguồn máy đọc được). `PageViewTracker` (`@ecom/tracking/react`) đặt trong layout storefront, gửi `track.page.viewed.v1` mỗi lần đổi đường dẫn; `referrer` bỏ query/hash. `/api/track` công khai (proxy cho qua) và dùng `withOptionalAuth` của `@ecom/auth`. Chi tiết phía server: [tracking-and-experiment](tracking-and-experiment.md) mục 4.1.

### 4.5 Trợ lý ở storefront (lát 2, đã cài)
- `components/agent/` trong app storefront: `AgentPanel` nằm ở layout nên có ở mọi trang và giữ cuộc trò chuyện khi chuyển trang; AI SDK (`ai` 7.1, `@ai-sdk/react` 4.0) chỉ tải khi khách mở khung. Seller-center (lát 3) cần dùng chung thì chuyển vào `packages/ui`.
- Trình duyệt chỉ gửi câu mới hoặc mã hành động vừa bấm, không gửi lại lịch sử. Bấm Duyệt là `sendMessage()` không kèm tin nhắn, nên stream nối tiếp vào đúng câu trả lời đang dở. Lỗi thì đọc lại cuộc trò chuyện từ server.
- Route BFF: `/api/agent/{conversations,messages,actions,mode,feedback}`, `/api/me/{addresses,consents}`. `/api/agent/actions` duyệt mandate ở identity bằng phiên của khách rồi mới gọi agent.
- Trình duyệt chỉ nhớ mã cuộc trò chuyện (localStorage); mã của tài khoản khác nhận 404 và bị bỏ.
- Câu trả lời của model hiện qua `RichText`: chỉ link `/p/<id>` bấm được; link ngoài, ảnh, HTML là chữ thường (A1).
- E2E: `make e2e-agent` chạy với model giả `tools/fake_llm` rồi trả lại model thật; `make e2e` bỏ qua nhóm này.

## 5. ML/AI (lớp 3)
Không. Khối gợi ý trên trang chủ (recsys) thuộc lát 1.

## 6. Vận hành (lớp 4)
- Một `frontend/Dockerfile` cho cả 3 app (`--build-arg APP=`), `output: standalone`, image ~290 MB, chạy user `node`; container nghe 3000; Traefik route theo host (compose-and-gateway). Compose: `deploy/compose/frontend.yml`, profile `frontend`.
- CI frontend: `pnpm turbo run lint typecheck test build` (chưa lọc theo thay đổi — 3 app build < 1 phút).
- Phiên bản: Next.js 16.5.1, React 19.3, TypeScript 5.9 (eslint-config-next chưa nhận TS ≥ 6.1), Tailwind 4.3, pnpm 10.34 (corepack), Node 22.
- Lỗi phía client gửi về OTel (*để lát 1*).

### 6.1 Trace BFF → service (US-0.8, đã cài 15/12/2026)
- Mỗi app có `src/instrumentation.ts` gọi `registerTelemetry("<app>")` của `@ecom/telemetry` (bọc `registerOTel` của `@vercel/otel` 2.3, theo hướng dẫn OpenTelemetry kèm Next.js 16.5). Exporter OTLP `http/protobuf` lấy từ env `OTEL_EXPORTER_OTLP_ENDPOINT` (compose: `http://jaeger:4318`).
- **Đã kiểm khi làm:** `@vercel/otel` mặc định chỉ gắn `traceparent` cho URL deploy của Vercel → phải khai `fetch.propagateContextUrls`. Ta chỉ cho phép host nội bộ (tên container không dấu chấm, `localhost`) — trace id không lộ ra Keycloak hay nhà cung cấp ngoài.
- **Đã kiểm khi làm:** Next.js dùng `@opentelemetry/api` cài trong repo (peer tuỳ chọn). Nếu bản đó có minor **cao hơn** bản mà `@vercel/otel` đăng ký TracerProvider global, API bỏ qua provider → Next không tạo span route (chỉ còn span `fetch`). `pnpm-workspace.yaml` ghim một bản (`overrides`, 1.9.1 — trong peer `<1.10` của `@vercel/otel`).
- `withAuth` gắn `X-Trace-ID` (trace id của span route) vào mọi phản hồi BFF; service Python gắn cùng header qua `ecom_common.tracing.TraceIdHeaderMiddleware` (API_GUIDELINES). Mở Jaeger theo id này thấy span `executing api route (app) /api/me` → `fetch GET http://identity:8000/...` → span của identity trong một trace.

## 7. Bảo mật và quyền riêng tư
- Token chỉ ở server; cookie `HttpOnly; Secure (EC2); SameSite=Lax`.
- Header bảo mật (CSP cơ bản, `X-Frame-Options`) đặt ở `next.config` hoặc middleware Traefik.
- Tracking không gửi PII (TRACKING_PLAN quy tắc).

## 8. Phương án đã cân nhắc
- Gọi API thẳng từ trình duyệt với token trong bộ nhớ: loại — lộ token qua XSS, cần CORS cho mọi service.
- Một app Next.js chung cho 3 mặt tiền: loại — trộn phân quyền và bundle; khó tách deploy.

## 9. Câu hỏi mở
- ~~Phiên bản Next.js~~ — đã chốt 16.5.1. RSC cho trang có tìm kiếm — chốt ở lát 1.
- Tracking SDK (`packages/tracking`, mục 4.4) chưa làm: chờ `tracking-ingest` (US-0.9).

## 10. Nguồn
[AI SDK — Stream protocols](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗 · [LogRocket — Best auth library for Next.js 2026](https://blog.logrocket.com/best-auth-library-nextjs-2026/) 📙 · [Phase Two — Next.js với Keycloak](https://phasetwo.io/docs/securing-applications/next/) 📘 · Code: `src/serving/streamlit_app/app.py`.
