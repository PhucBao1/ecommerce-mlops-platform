import { createAuthProxy } from "@ecom/auth/proxy";

import { APP } from "./auth";

// /api/track: khách chưa đăng nhập cũng được ghi nhận hành vi (TRACKING_PLAN)
const PUBLIC = ["/login", "/403", "/api/logout", "/api/track", "/api/suggest", "/api/cart"];
const PROTECTED = ["/account", "/checkout", "/orders", "/api"];

const under = (pathname: string, prefix: string) => pathname === prefix || pathname.startsWith(`${prefix}/`);

export const proxy = createAuthProxy({
  app: APP,
  requiredRoles: [],
  isProtected: (pathname) => !PUBLIC.some((p) => under(pathname, p)) && PROTECTED.some((p) => under(pathname, p)),
});

export const config = {
  // Bỏ tài nguyên tĩnh và chính các route của next-auth
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/auth).*)"],
};
