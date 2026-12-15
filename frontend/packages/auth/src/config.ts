import type { CookiesOptions, NextAuthOptions } from "next-auth";
import KeycloakProvider from "next-auth/providers/keycloak";

import {
  claimsFromAccessToken,
  needsRefresh,
  refreshAccessToken,
  type OidcClientConfig,
  type Role,
  type StoredToken,
} from "./token";

export type AppName = "storefront" | "seller" | "ops";

declare module "next-auth" {
  interface Session {
    /** Chỉ dữ liệu hiển thị — access/refresh token không bao giờ có trong session gửi về trình duyệt. */
    roles: Role[];
    sellerId: string | null;
    error?: "RefreshAccessTokenError";
  }
}

export interface AuthEnv extends OidcClientConfig {
  secret: string;
  /** URL công khai của app (NEXTAUTH_URL), ví dụ http://shop.localhost */
  baseUrl: string;
}

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} chưa được set`);
  return value;
}

/** Đọc env lúc chạy (không lúc build) — `next build` trong CI không cần secret. */
export function authEnv(): AuthEnv {
  return {
    issuer: required("OIDC_ISSUER").replace(/\/$/, ""),
    clientId: required("OIDC_CLIENT_ID"),
    clientSecret: required("OIDC_CLIENT_SECRET"),
    secret: required("NEXTAUTH_SECRET"),
    baseUrl: required("NEXTAUTH_URL").replace(/\/$/, ""),
  };
}

export function useSecureCookies(env: AuthEnv): boolean {
  return env.baseUrl.startsWith("https://");
}

/** Tên cookie riêng từng app: chạy dev trên localhost:3000/3001/3002 thì cookie dùng chung host. */
export function sessionCookieName(app: AppName): string {
  return `${app}.session-token`;
}

function cookies(app: AppName, secure: boolean): CookiesOptions {
  const options = { httpOnly: true, sameSite: "lax" as const, path: "/", secure };
  return {
    sessionToken: { name: sessionCookieName(app), options },
    callbackUrl: { name: `${app}.callback-url`, options },
    csrfToken: { name: `${app}.csrf-token`, options },
    pkceCodeVerifier: { name: `${app}.pkce.code_verifier`, options: { ...options, maxAge: 900 } },
    state: { name: `${app}.state`, options: { ...options, maxAge: 900 } },
    nonce: { name: `${app}.nonce`, options },
  };
}

const cache = new Map<AppName, NextAuthOptions>();

export function authOptions(app: AppName): NextAuthOptions {
  const cached = cache.get(app);
  if (cached) return cached;
  const env = authEnv();
  const options: NextAuthOptions = {
    secret: env.secret,
    providers: [
      KeycloakProvider({
        clientId: env.clientId,
        clientSecret: env.clientSecret,
        issuer: env.issuer,
        checks: ["pkce", "state"],
      }),
    ],
    session: { strategy: "jwt", maxAge: 30 * 60 },
    cookies: cookies(app, useSecureCookies(env)),
    useSecureCookies: useSecureCookies(env),
    pages: { signIn: "/login" },
    callbacks: {
      async jwt({ token, account }) {
        if (account?.access_token) {
          const stored: StoredToken = {
            sub: token.sub,
            name: token.name,
            email: token.email,
            accessToken: account.access_token,
            refreshToken: account.refresh_token,
            idToken: account.id_token,
            expiresAt: account.expires_at,
            ...claimsFromAccessToken(account.access_token),
          };
          return stored;
        }
        // getServerSession trong server component không ghi lại cookie được → proxy.ts
        // làm mới và ghi cookie; đây chỉ là lưới an toàn.
        const stored = token as StoredToken;
        return needsRefresh(stored) ? refreshAccessToken(stored, env) : stored;
      },
      async session({ session, token }) {
        const stored = token as StoredToken;
        return {
          expires: session.expires,
          user: { name: session.user?.name ?? null, email: session.user?.email ?? null },
          roles: stored.roles ?? [],
          sellerId: stored.sellerId ?? null,
          ...(stored.error ? { error: stored.error } : {}),
        };
      },
    },
  };
  cache.set(app, options);
  return options;
}
