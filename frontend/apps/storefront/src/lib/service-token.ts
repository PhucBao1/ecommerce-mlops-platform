import "server-only";

let cached: { token: string; expiresAt: number } | undefined;

/** Token của chính BFF (client credentials), chỉ dùng cho giỏ của khách chưa đăng nhập. */
export async function serviceToken(): Promise<string> {
  if (cached && cached.expiresAt > Date.now()) return cached.token;
  const res = await fetch(`${process.env.OIDC_ISSUER}/protocol/openid-connect/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "client_credentials",
      client_id: process.env.SVC_CLIENT_ID ?? "svc-storefront",
      client_secret: process.env.SVC_CLIENT_SECRET ?? "",
    }),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Keycloak trả ${res.status} khi xin token service`);
  const body = (await res.json()) as { access_token: string; expires_in: number };
  cached = { token: body.access_token, expiresAt: Date.now() + (body.expires_in - 30) * 1000 };
  return cached.token;
}
