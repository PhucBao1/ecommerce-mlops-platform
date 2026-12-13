# Design doc: frontend-foundation

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 0 · Service: storefront, seller, ops (khung)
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
  packages/config        # eslint, tsconfig, tailwind preset
  turbo.json  pnpm-workspace.yaml
```

### 4.2 Mô hình BFF
- Trình duyệt **không bao giờ** giữ access token. Server component và route handler đọc token từ session (cookie mã hóa, HTTP-only) qua `packages/auth`, rồi gọi service nội bộ (`http://catalog:8000`).
- Client component cần dữ liệu → gọi route handler cùng origin (`/api/...`), không gọi thẳng `api.localhost`. → Không cần CORS cho service; CSRF xử lý bằng cookie `SameSite=Lax` + kiểm `Origin` ở route handler ghi dữ liệu.
- Next.js 16 đổi `middleware.ts` thành `proxy.ts` (hàm export tên `proxy`, chạy Node.js runtime; `middleware.ts` vẫn chạy nhưng deprecated; codemod `npx @next/codemod@canary middleware-to-proxy .`) — đã kiểm trên tài liệu Next.js 13/12/2026. Chặn route theo vai trò đặt ở `proxy.ts`.

### 4.3 API client
- `pnpm gen:api` đọc `docs/reference/openapi/*.json` → sinh type + hàm gọi (công cụ: `openapi-typescript` + `openapi-fetch`). So sánh 13/12/2026: cặp này nhỏ nhất (một file `.d.ts`, runtime ~3 KB), hợp với BFF vì lời gọi nằm trong route handler viết tay. Hey API (`@hey-api/openapi-ts`) sinh SDK đầy đủ nhưng còn 0.x (dễ vỡ giữa bản minor); Orval hợp khi cần hook TanStack Query (output rất lớn) — chưa cần ở lát 0.
- CI fail nếu OpenAPI đổi mà client chưa sinh lại.

### 4.4 Tracking SDK (`packages/tracking`)
- `track(eventName, props)` kiểm tên thuộc danh sách sinh từ TRACKING_PLAN (kiểu TS union) → sai tên là lỗi biên dịch.
- Gom batch (tối đa 20 event hoặc 5 giây), gửi `POST /api/track` (route handler) → `tracking-ingest`. Dùng `navigator.sendBeacon` khi rời trang.
- `session_id` sinh ở client (cookie 30 phút trượt); `user_id` do BFF gắn từ session, client không tự gửi.

### 4.5 AgentPanel nối agent hiện tại
- Lát 0: route handler `/api/agent/chat` gọi `agent:8003/chat/stream`, đính token user (sau identity-and-auth), chuyển stream về trình duyệt.
- Lát 2 đổi sang UI message stream của AI SDK (SSE, header `x-vercel-ai-ui-message-stream: v1`, có `tool-approval-request`) — [AI SDK stream protocol](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗 (đã đọc ở ARCHITECTURE_V2). Lát 0 chỉ dựng component và hiển thị text.

## 5. ML/AI (lớp 3)
Không. Khối gợi ý trên trang chủ (recsys) thuộc lát 1.

## 6. Vận hành (lớp 4)
- Mỗi app một Dockerfile `output: standalone`; container nghe 3000; Traefik route theo host (compose-and-gateway).
- CI frontend: `pnpm turbo lint typecheck test build --filter=...[origin/main]`.
- Lỗi phía client gửi về OTel (*để lát 1*).

## 7. Bảo mật và quyền riêng tư
- Token chỉ ở server; cookie `HttpOnly; Secure (EC2); SameSite=Lax`.
- Header bảo mật (CSP cơ bản, `X-Frame-Options`) đặt ở `next.config` hoặc middleware Traefik.
- Tracking không gửi PII (TRACKING_PLAN quy tắc).

## 8. Phương án đã cân nhắc
- Gọi API thẳng từ trình duyệt với token trong bộ nhớ: loại — lộ token qua XSS, cần CORS cho mọi service.
- Một app Next.js chung cho 3 mặt tiền: loại — trộn phân quyền và bundle; khó tách deploy.

## 9. Câu hỏi mở
- Phiên bản Next.js cụ thể và React Server Components cho trang có tìm kiếm — chốt khi khởi tạo.

## 10. Nguồn
[AI SDK — Stream protocols](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗 · [LogRocket — Best auth library for Next.js 2026](https://blog.logrocket.com/best-auth-library-nextjs-2026/) 📙 · [Next.js — proxy.ts](https://nextjs.org/docs/app/api-reference/file-conventions/proxy) 📘 · [Next.js — middleware to proxy](https://nextjs.org/docs/messages/middleware-to-proxy) 📘 · [openapi-typescript vs Hey API vs Orval vs Kubb (dev.to)](https://dev.to/nyaomaru/which-openapi-codegen-should-you-choose-openapi-typescript-vs-hey-api-vs-orval-vs-kubb-100p) 📙 · [Phase Two — Next.js với Keycloak](https://phasetwo.io/docs/securing-applications/next/) 📘 · Code: `src/serving/streamlit_app/app.py`.
