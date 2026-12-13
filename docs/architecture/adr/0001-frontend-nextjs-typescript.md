# ADR-0001: Frontend dùng Next.js + TypeScript

Trạng thái: **Accepted** · Ngày chấp nhận: 12/12/2026 · Phiên bản: 1 · Người quyết định: chủ dự án
Liên quan: ARCHITECTURE_V2 mục 14; ADR-0010

## Bối cảnh
- Dự án chọn làm web app thật cho 3 mặt tiền (người mua, người bán, vận hành) thay cho Streamlit demo.
- Yêu cầu: trang sản phẩm/danh mục cần render phía server (SEO, tốc độ tải đầu); khung agent cần stream token và hiển thị thẻ duyệt hành động; một người phát triển.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **Next.js + TS** | Render phía server + client; route handler làm BFF; hệ sinh thái lớn; AI SDK có `useChat` và stream protocol hỗ trợ tool approval | Phức tạp hơn SPA; cần hiểu server/client component |
| React SPA (Vite) + TS | Đơn giản | Không có render phía server, cần BFF riêng |
| Vue/Nuxt | Tương đương Next.js | Chủ dự án không chọn; ít tài liệu cho AI SDK |
| Giữ Streamlit | Đã có | Không làm được UX sản phẩm thật (thẻ duyệt, nhiều mặt tiền, SEO) |

## Quyết định
Dùng **Next.js (App Router) + TypeScript** cho cả 3 app trong một monorepo. Lý do chính: render phía server cho storefront, route handler làm BFF giữ token phía server, và stream protocol của AI SDK có sẵn part `tool-approval-request`/`tool-approval-response` cho agent ([AI SDK](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol)).

## Hệ quả
- Endpoint `/chat/stream` của agent phải đổi sang UI message stream protocol (SSE, header `x-vercel-ai-ui-message-stream: v1`).
- Streamlit giữ lại làm công cụ nội bộ cho tới khi `ops` app thay thế.
- Cần chiến lược test frontend (Vitest, Playwright) — xem `docs/quality/TEST_STRATEGY.md`.
