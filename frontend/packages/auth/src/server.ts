import NextAuth, { getServerSession, type Session } from "next-auth";
import { getToken } from "next-auth/jwt";
import { cookies, headers } from "next/headers";
import { connection, NextResponse, type NextRequest } from "next/server";

import { withTraceIdHeader } from "@ecom/telemetry";

import { isSessionCookie } from "./cookie-chunks";
import { authEnv, authOptions, sessionCookieName, useSecureCookies, type AppName } from "./config";
import { needsRefresh, refreshAccessToken, type StoredToken } from "./token";

export async function getSession(app: AppName): Promise<Session | null> {
  // Trang theo phiên luôn render lúc request, không prerender lúc build (env chưa có)
  await connection();
  return getServerSession(authOptions(app));
}

async function readStoredToken(app: AppName): Promise<StoredToken | null> {
  await connection();
  const env = authEnv();
  const cookieStore = await cookies();
  const req = {
    cookies: Object.fromEntries(cookieStore.getAll().map((c) => [c.name, c.value])),
    headers: Object.fromEntries((await headers()).entries()),
  };
  // getToken chỉ đọc req.cookies/req.headers; kiểu khai báo đòi NextRequest đầy đủ
  const token = await getToken({
    req: req as unknown as NextRequest,
    secret: env.secret,
    cookieName: sessionCookieName(app),
    secureCookie: useSecureCookies(env),
  });
  return token as StoredToken | null;
}

/**
 * Access token để BFF gọi service nội bộ. Proxy đã làm mới và ghi cookie trước khi
 * request tới đây; nếu vẫn sắp hết hạn (request dài) thì làm mới tại chỗ, không ghi lại.
 */
export async function getAccessToken(app: AppName): Promise<string | null> {
  const token = await readStoredToken(app);
  if (!token?.accessToken || token.error) return null;
  const fresh = needsRefresh(token) ? await refreshAccessToken(token, authEnv()) : token;
  return fresh.error ? null : (fresh.accessToken ?? null);
}

/** Route handler ghi dữ liệu: chỉ nhận request cùng origin (CSRF — cookie SameSite=Lax + kiểm Origin). */
export function isSameOrigin(req: Request): boolean {
  const origin = req.headers.get("origin");
  return origin !== null && origin === new URL(authEnv().baseUrl).origin;
}

function problem(status: number, code: string, detail: string): NextResponse {
  return NextResponse.json(
    { type: "about:blank", title: code, status, code, detail },
    { status, headers: { "Content-Type": "application/problem+json" } },
  );
}

type Handler = (req: NextRequest, accessToken: string) => Promise<Response>;

/** Bọc route handler BFF: cần đăng nhập; method ghi phải cùng origin. */
export function withAuth(app: AppName, handler: Handler) {
  return async (req: NextRequest): Promise<Response> => {
    if (!["GET", "HEAD"].includes(req.method) && !isSameOrigin(req)) {
      return withTraceIdHeader(problem(403, "CSRF_ORIGIN_MISMATCH", "Request không đến từ chính app"));
    }
    const accessToken = await getAccessToken(app);
    if (!accessToken) return withTraceIdHeader(problem(401, "UNAUTHENTICATED", "Cần đăng nhập"));
    // US-0.8: BFF trả X-Trace-ID — cùng trace với span của service phía sau (traceparent qua fetch)
    return withTraceIdHeader(await handler(req, accessToken));
  };
}

/**
 * Như `withAuth` nhưng cho khách chưa đăng nhập (token = null), ví dụ `/api/track`.
 * Có phiên thì đính token để service lấy danh tính từ JWT, không từ body.
 */
export function withOptionalAuth(app: AppName, handler: (req: NextRequest, accessToken: string | null) => Promise<Response>) {
  return async (req: NextRequest): Promise<Response> => {
    if (!["GET", "HEAD"].includes(req.method) && !isSameOrigin(req)) {
      return withTraceIdHeader(problem(403, "CSRF_ORIGIN_MISMATCH", "Request không đến từ chính app"));
    }
    return withTraceIdHeader(await handler(req, await getAccessToken(app)));
  };
}

/**
 * POST /api/logout: xoá cookie phiên rồi chuyển sang end-session của Keycloak,
 * nếu không phiên SSO ở Keycloak còn và lần đăng nhập sau tự vào lại.
 */
export function createLogoutHandler(app: AppName) {
  return async (req: NextRequest): Promise<Response> => {
    if (!isSameOrigin(req)) return problem(403, "CSRF_ORIGIN_MISMATCH", "Request không đến từ chính app");
    const env = authEnv();
    const token = await readStoredToken(app);
    const url = new URL(`${env.issuer}/protocol/openid-connect/logout`);
    url.searchParams.set("client_id", env.clientId);
    url.searchParams.set("post_logout_redirect_uri", `${env.baseUrl}/`);
    if (token?.idToken) url.searchParams.set("id_token_hint", token.idToken);
    const res = NextResponse.redirect(url, 303);
    for (const c of req.cookies.getAll()) {
      if (c.name.startsWith(`${app}.`) || isSessionCookie(c.name, sessionCookieName(app))) {
        res.cookies.set(c.name, "", { path: "/", maxAge: 0 });
      }
    }
    return res;
  };
}

/** /api/auth/[...nextauth]: tạo handler lúc có request (env chưa có lúc `next build`). */
export function createAuthRouteHandlers(app: AppName) {
  type Ctx = { params: Promise<{ nextauth: string[] }> };
  const handler = async (req: NextRequest, ctx: Ctx) => NextAuth(req, ctx, authOptions(app));
  return { GET: handler, POST: handler };
}
