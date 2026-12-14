import { encode, getToken } from "next-auth/jwt";
import { NextResponse, type NextRequest } from "next/server";

import { chunkCookie, isSessionCookie } from "./cookie-chunks";
import { authEnv, sessionCookieName, useSecureCookies, type AppName } from "./config";
import { hasAnyRole, needsRefresh, refreshAccessToken, type Role, type StoredToken } from "./token";

export interface AuthProxyOptions {
  app: AppName;
  /** Vai trò được vào app; rỗng = mọi người đã đăng nhập */
  requiredRoles: Role[];
  /** Đường dẫn cần đăng nhập (proxy vẫn làm mới token trên mọi đường dẫn khớp matcher) */
  isProtected: (pathname: string) => boolean;
}

const SESSION_MAX_AGE = 30 * 60;

function denied(req: NextRequest, status: 401 | 403): NextResponse {
  if (req.nextUrl.pathname.startsWith("/api/")) {
    const code = status === 401 ? "UNAUTHENTICATED" : "ROLE_REQUIRED";
    return NextResponse.json(
      { type: "about:blank", title: code, status, code },
      { status, headers: { "Content-Type": "application/problem+json" } },
    );
  }
  if (status === 401) {
    const login = new URL("/login", req.url);
    login.searchParams.set("callbackUrl", req.nextUrl.pathname + req.nextUrl.search);
    return NextResponse.redirect(login);
  }
  // Rewrite (không redirect): URL giữ nguyên, trang 403 render thay, không chạm dữ liệu trang gốc
  return NextResponse.rewrite(new URL("/403", req.url), { status: 403 });
}

/**
 * proxy.ts (Next.js 16 đổi tên middleware → proxy): làm mới access token sắp hết hạn
 * và ghi lại cookie phiên (US-0.3 AC4), chặn route theo đăng nhập/vai trò (AC3).
 */
export function createAuthProxy(opts: AuthProxyOptions) {
  return async function proxy(req: NextRequest): Promise<NextResponse> {
    const env = authEnv();
    const cookieName = sessionCookieName(opts.app);
    let token = (await getToken({
      req,
      secret: env.secret,
      cookieName,
      secureCookie: useSecureCookies(env),
    })) as StoredToken | null;

    let refreshed: StoredToken | null = null;
    if (token && !token.error && needsRefresh(token)) {
      refreshed = await refreshAccessToken(token, env);
      token = refreshed;
    }

    // Tên cookie phiên ban đầu — chụp trước khi sửa req.cookies để biết mảnh cũ nào cần xoá
    const originalNames = req.cookies.getAll().map((c) => c.name).filter((n) => isSessionCookie(n, cookieName));

    const authenticated = !!token?.accessToken && !token.error;
    let res: NextResponse;
    if (opts.isProtected(req.nextUrl.pathname) && !authenticated) {
      res = denied(req, 401);
    } else if (opts.isProtected(req.nextUrl.pathname) && !hasAnyRole(token?.roles, opts.requiredRoles)) {
      res = denied(req, 403);
    } else {
      if (refreshed) {
        // Handler phía sau đọc cookie của request → thay luôn trong request
        const value = await encode({ token: refreshed, secret: env.secret, maxAge: SESSION_MAX_AGE });
        for (const name of originalNames) req.cookies.delete(name);
        for (const chunk of chunkCookie(cookieName, value)) req.cookies.set(chunk.name, chunk.value);
      }
      res = NextResponse.next({ request: { headers: req.headers } });
    }

    if (refreshed) await writeSessionCookie(res, originalNames, cookieName, refreshed, env.secret, useSecureCookies(env));
    return res;
  };
}

async function writeSessionCookie(
  res: NextResponse,
  originalNames: string[],
  cookieName: string,
  token: StoredToken,
  secret: string,
  secure: boolean,
): Promise<void> {
  const options = { httpOnly: true, sameSite: "lax" as const, path: "/", secure, maxAge: SESSION_MAX_AGE };
  const chunks = token.error ? [] : chunkCookie(cookieName, await encode({ token, secret, maxAge: SESSION_MAX_AGE }));
  const keep = new Set(chunks.map((c) => c.name));
  for (const name of originalNames) {
    if (!keep.has(name)) res.cookies.set(name, "", { ...options, maxAge: 0 });
  }
  // Làm mới lỗi (refresh token hết hạn/bị thu hồi) → xoá phiên, lần sau đăng nhập lại
  for (const chunk of chunks) res.cookies.set(chunk.name, chunk.value, options);
}
