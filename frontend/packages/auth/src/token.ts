/**
 * Phần thuần của token: đọc claim, quyết định làm mới, gọi refresh grant.
 * Tách khỏi next-auth để test được không cần Next.js.
 */

export const BUSINESS_ROLES = ["buyer", "seller", "ops", "admin"] as const;
export type Role = (typeof BUSINESS_ROLES)[number];

/** Token lưu trong cookie phiên (JWE HTTP-only do next-auth mã hóa) — không bao giờ gửi về trình duyệt. */
export interface StoredToken {
  accessToken?: string;
  refreshToken?: string;
  idToken?: string;
  /** Giây epoch access token hết hạn */
  expiresAt?: number;
  roles?: Role[];
  sellerId?: string | null;
  error?: "RefreshAccessTokenError";
  [key: string]: unknown;
}

/** Làm mới khi còn dưới ngần này giây — tránh gửi token sắp hết hạn tới service. */
export const REFRESH_SKEW_SECONDS = 30;

export function decodeJwtPayload(jwt: string): Record<string, unknown> {
  const part = jwt.split(".")[1];
  if (!part) return {};
  try {
    return JSON.parse(Buffer.from(part, "base64url").toString("utf8")) as Record<string, unknown>;
  } catch {
    return {};
  }
}

/**
 * Vai trò và seller_id lấy từ access token. Token này vừa nhận qua kênh server–server
 * (token endpoint) nên không cần xác minh chữ ký ở đây; service vẫn tự xác minh khi nhận.
 */
export function claimsFromAccessToken(accessToken: string): Pick<StoredToken, "roles" | "sellerId"> {
  const claims = decodeJwtPayload(accessToken);
  const realmRoles = (claims.realm_access as { roles?: unknown } | undefined)?.roles;
  const roles = Array.isArray(realmRoles)
    ? BUSINESS_ROLES.filter((r) => realmRoles.includes(r))
    : [];
  const sellerId = typeof claims.seller_id === "string" ? claims.seller_id : null;
  return { roles, sellerId };
}

export function needsRefresh(token: StoredToken, nowSeconds = Date.now() / 1000): boolean {
  if (!token.accessToken || !token.expiresAt) return false;
  return token.expiresAt - REFRESH_SKEW_SECONDS <= nowSeconds;
}

export function hasAnyRole(roles: readonly string[] | undefined, required: readonly Role[]): boolean {
  if (required.length === 0) return true;
  return required.some((r) => roles?.includes(r));
}

export interface OidcClientConfig {
  issuer: string;
  clientId: string;
  clientSecret: string;
}

type TokenResponse = {
  access_token: string;
  refresh_token?: string;
  id_token?: string;
  expires_in: number;
};

/** Refresh grant tới Keycloak. Lỗi → giữ token cũ kèm `error` để lần sau bắt đăng nhập lại. */
export async function refreshAccessToken(
  token: StoredToken,
  cfg: OidcClientConfig,
  fetchImpl: typeof fetch = fetch,
): Promise<StoredToken> {
  if (!token.refreshToken) return { ...token, error: "RefreshAccessTokenError" };
  try {
    const res = await fetchImpl(`${cfg.issuer}/protocol/openid-connect/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        grant_type: "refresh_token",
        refresh_token: token.refreshToken,
        client_id: cfg.clientId,
        client_secret: cfg.clientSecret,
      }),
      cache: "no-store",
    });
    if (!res.ok) return { ...token, error: "RefreshAccessTokenError" };
    const body = (await res.json()) as TokenResponse;
    return {
      ...token,
      accessToken: body.access_token,
      // Keycloak có thể không trả refresh token mới — giữ cái cũ
      refreshToken: body.refresh_token ?? token.refreshToken,
      idToken: body.id_token ?? token.idToken,
      expiresAt: Math.floor(Date.now() / 1000) + body.expires_in,
      ...claimsFromAccessToken(body.access_token),
      error: undefined,
    };
  } catch {
    return { ...token, error: "RefreshAccessTokenError" };
  }
}
