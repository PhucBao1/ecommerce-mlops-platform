# ADR-0011: Thư viện đăng nhập cho Next.js — next-auth v4 sau một lớp bọc

Trạng thái: **Accepted** · Ngày: 12/12/2026
Liên quan: [ADR-0005](0005-identity-provider-keycloak.md), [ADR-0001](0001-frontend-nextjs-typescript.md), design doc [frontend-foundation](../../design/frontend-foundation.md), [identity-and-auth](../../design/identity-and-auth.md)

## Bối cảnh
- IdP là Keycloak (ADR-0005). Frontend chỉ cần một **OIDC client** chạy phía server (BFF): giữ access/refresh token trong cookie mã hóa, làm mới token, đính token khi gọi API.
- Không cần thư viện quản lý user/mật khẩu — Keycloak làm việc đó.

## Các phương án
| Phương án | Tình trạng (đọc 12/2026) | Ưu | Nhược |
|---|---|---|---|
| **next-auth v4** (NextAuth.js) | Bản `latest` 4.24.x, vẫn nhận bản vá bảo mật ([bài phân tích registry 10/2026](https://javascript.plainenglish.io/next-auth-v5-has-been-in-beta-for-3-years-better-auth-now-gets-1-8x-its-downloads-4d9b016698ed) 📙); có ví dụ chạy với Next.js 16 + Keycloak giữ token trong cookie HTTP-only mã hóa ([Phase Two](https://phasetwo.io/docs/securing-applications/next/) 📘) | Ổn định, provider Keycloak có sẵn, nhiều tài liệu | Chế độ bảo trì, không có tính năng mới |
| Auth.js v5 (`next-auth@beta`) | Vẫn beta sau nhiều năm ([thảo luận GitHub](https://github.com/nextauthjs/next-auth/discussions/13382) 📙); mẫu tài liệu dùng `middleware` gặp lỗi trên Next.js 16 vì đổi thành `proxy` ([LogRocket](https://blog.logrocket.com/best-auth-library-nextjs-2026/) 📙) | API mới hơn | Beta, ít người duy trì |
| Better Auth | Tiếp quản Auth.js từ 9/2025; Auth.js chỉ còn nhận vá bảo mật và lỗi khẩn, dự án mới được khuyên cân nhắc Better Auth ([thông báo](https://github.com/nextauthjs/next-auth/discussions/13252) 📘, [OpenCollective](https://opencollective.com/nextauth) 📙) | Đang phát triển mạnh | Hướng về tự quản lý user + DB; cách dùng như OIDC client thuần cho Keycloak **chưa research** |
| `openid-client` tự ráp | Thư viện OIDC chuẩn | Ít phụ thuộc | Tự viết session, refresh, CSRF |

## Quyết định (đề xuất)
Dùng **next-auth v4 + provider Keycloak**, nhưng chỉ gọi qua gói `frontend/packages/auth` với giao diện nhỏ: `getSession()`, `getAccessToken()` (tự làm mới), `signIn()`, `signOut()`, `withAuth(handler)`. Ba app không import `next-auth` trực tiếp.

Lý do: cần thứ ổn định để bắt đầu; phần dùng chỉ là OIDC client; lớp bọc giữ chi phí đổi sang Better Auth hoặc `openid-client` ở mức một gói.

## Hệ quả
- Kiểm tra lại ADR này trước lát 2 (khi cần thêm luồng token cho agent ở BFF).
- Spike lát 0: đăng nhập + refresh + đăng xuất (end-session Keycloak) trên Next.js bản đang dùng, chạy trong Docker.
- Nguồn về tình trạng thư viện phần lớn là bài viết cộng đồng (📙); thông báo chính thức chỉ xác nhận việc chuyển giao duy trì.

## Kết quả spike (14/12/2026)
Chạy trong Docker với Next.js 16.5.1 + Keycloak 26.4.2: đăng nhập (PKCE), làm mới token trong `proxy.ts`, đăng xuất qua end-session, chặn vai trò đều chạy (frontend-foundation mục 4.2). next-auth 4.24.15 khai báo peer `next ^16`, tự `await context.params` của App Router. Ba app chỉ import `@ecom/auth`.
