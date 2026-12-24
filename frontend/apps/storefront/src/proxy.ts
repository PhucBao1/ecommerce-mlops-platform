import type { NextRequest } from "next/server";

import { createAuthProxy } from "@ecom/auth/proxy";

import { APP } from "./auth";
import { VISITOR_COOKIE, VISITOR_MAX_AGE } from "./lib/visitor";

// /api/track: khách chưa đăng nhập cũng được ghi nhận hành vi (TRACKING_PLAN)
const PUBLIC = ["/login", "/403", "/api/logout", "/api/track", "/api/suggest", "/api/cart"];
const PROTECTED = ["/account", "/checkout", "/orders", "/api"];

const under = (pathname: string, prefix: string) => pathname === prefix || pathname.startsWith(`${prefix}/`);

const authProxy = createAuthProxy({
  app: APP,
  requiredRoles: [],
  isProtected: (pathname) => !PUBLIC.some((p) => under(pathname, p)) && PROTECTED.some((p) => under(pathname, p)),
});

/** Gắn cookie khách trước khi trang render, để lần mở đầu tiên đã có nhóm thí nghiệm ổn định. */
export async function proxy(req: NextRequest) {
  const isNew = !req.cookies.has(VISITOR_COOKIE);
  if (isNew) req.cookies.set(VISITOR_COOKIE, crypto.randomUUID());
  const visitor = req.cookies.get(VISITOR_COOKIE)!.value;
  const res = await authProxy(req);
  if (isNew) {
    res.cookies.set(VISITOR_COOKIE, visitor, {
      httpOnly: true, sameSite: "lax", path: "/", maxAge: VISITOR_MAX_AGE, secure: req.nextUrl.protocol === "https:",
    });
  }
  return res;
}

export const config = {
  // Bỏ tài nguyên tĩnh và chính các route của next-auth
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/auth).*)"],
};
