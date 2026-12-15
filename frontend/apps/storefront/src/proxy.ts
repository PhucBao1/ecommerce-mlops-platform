import { createAuthProxy } from "@ecom/auth/proxy";

import { APP } from "./auth";

// /api/track: khách chưa đăng nhập cũng được ghi nhận hành vi (TRACKING_PLAN)
const PUBLIC = ["/login", "/403", "/api/logout", "/api/track"];

export const proxy = createAuthProxy({
  app: APP,
  requiredRoles: [],
  isProtected: (pathname) => !PUBLIC.includes(pathname) && (pathname.startsWith("/account") || pathname.startsWith("/api/")),
});

export const config = {
  // Bỏ tài nguyên tĩnh và chính các route của next-auth
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/auth).*)"],
};
