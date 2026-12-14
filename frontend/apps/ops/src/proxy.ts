import { createAuthProxy } from "@ecom/auth/proxy";

import { APP } from "./auth";

const PUBLIC = ["/login", "/403", "/api/logout"];

export const proxy = createAuthProxy({
  app: APP,
  requiredRoles: ["ops", "admin"],
  isProtected: (pathname) => !PUBLIC.includes(pathname),
});

export const config = {
  // Bỏ tài nguyên tĩnh và chính các route của next-auth
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/auth).*)"],
};
