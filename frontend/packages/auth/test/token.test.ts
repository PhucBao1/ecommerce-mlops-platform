import { describe, expect, it, vi } from "vitest";

import { chunkCookie, CHUNK_SIZE, isSessionCookie } from "../src/cookie-chunks";
import {
  claimsFromAccessToken,
  hasAnyRole,
  needsRefresh,
  refreshAccessToken,
  type StoredToken,
} from "../src/token";

const cfg = { issuer: "http://auth.localhost/realms/ecom", clientId: "storefront", clientSecret: "s" };

function fakeJwt(claims: Record<string, unknown>): string {
  const b64 = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");
  return `${b64({ alg: "RS256" })}.${b64(claims)}.sig`;
}

describe("claimsFromAccessToken", () => {
  it("chỉ lấy 4 vai trò nghiệp vụ và seller_id", () => {
    const token = fakeJwt({
      realm_access: { roles: ["seller", "buyer", "offline_access", "default-roles-ecom"] },
      seller_id: "s-0001",
    });
    expect(claimsFromAccessToken(token)).toEqual({ roles: ["buyer", "seller"], sellerId: "s-0001" });
  });

  it("token hỏng → không vai trò", () => {
    expect(claimsFromAccessToken("khong-phai-jwt")).toEqual({ roles: [], sellerId: null });
  });
});

describe("US-0.3 AC3 hasAnyRole (chặn app theo vai trò)", () => {
  it("buyer không vào được seller", () => {
    expect(hasAnyRole(["buyer"], ["seller"])).toBe(false);
  });
  it("ops vào được ops, admin cũng được", () => {
    expect(hasAnyRole(["ops"], ["ops", "admin"])).toBe(true);
    expect(hasAnyRole(["admin"], ["ops", "admin"])).toBe(true);
  });
  it("không yêu cầu vai trò → ai đăng nhập cũng được", () => {
    expect(hasAnyRole([], [])).toBe(true);
  });
});

describe("US-0.3 AC4 làm mới token", () => {
  const now = 1_000_000;

  it("làm mới khi còn dưới 30 giây", () => {
    expect(needsRefresh({ accessToken: "a", expiresAt: now + 29 }, now)).toBe(true);
    expect(needsRefresh({ accessToken: "a", expiresAt: now + 120 }, now)).toBe(false);
  });

  it("refresh grant thành công → token mới, giữ refresh token cũ nếu Keycloak không trả", async () => {
    const access = fakeJwt({ realm_access: { roles: ["buyer"] } });
    const fetchImpl = vi.fn(async () =>
      Response.json({ access_token: access, expires_in: 300 }),
    ) as unknown as typeof fetch;
    const old: StoredToken = { accessToken: "old", refreshToken: "r1", expiresAt: 1 };

    const fresh = await refreshAccessToken(old, cfg, fetchImpl);

    expect(fresh.accessToken).toBe(access);
    expect(fresh.refreshToken).toBe("r1");
    expect(fresh.roles).toEqual(["buyer"]);
    expect(fresh.error).toBeUndefined();
    expect(fresh.expiresAt).toBeGreaterThan(Date.now() / 1000 + 250);
    const [url, init] = (fetchImpl as unknown as ReturnType<typeof vi.fn>).mock.calls[0]!;
    expect(url).toBe(`${cfg.issuer}/protocol/openid-connect/token`);
    expect(String((init as RequestInit).body)).toContain("grant_type=refresh_token");
  });

  it("refresh token hết hạn (400) → đánh dấu lỗi để bắt đăng nhập lại", async () => {
    const fetchImpl = vi.fn(async () => new Response("{}", { status: 400 })) as unknown as typeof fetch;
    const fresh = await refreshAccessToken({ accessToken: "a", refreshToken: "r" }, cfg, fetchImpl);
    expect(fresh.error).toBe("RefreshAccessTokenError");
  });

  it("không có refresh token → lỗi, không gọi mạng", async () => {
    const fetchImpl = vi.fn() as unknown as typeof fetch;
    const fresh = await refreshAccessToken({ accessToken: "a" }, cfg, fetchImpl);
    expect(fresh.error).toBe("RefreshAccessTokenError");
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});

describe("cookie phiên chia mảnh", () => {
  it("nhỏ → một cookie", () => {
    expect(chunkCookie("storefront.session-token", "abc")).toEqual([
      { name: "storefront.session-token", value: "abc" },
    ]);
  });

  it("lớn → .0 .1 ghép lại đúng", () => {
    const value = "x".repeat(CHUNK_SIZE + 10);
    const chunks = chunkCookie("storefront.session-token", value);
    expect(chunks.map((c) => c.name)).toEqual(["storefront.session-token.0", "storefront.session-token.1"]);
    expect(chunks.map((c) => c.value).join("")).toBe(value);
  });

  it("nhận diện mảnh của đúng phiên", () => {
    expect(isSessionCookie("storefront.session-token.3", "storefront.session-token")).toBe(true);
    expect(isSessionCookie("storefront.csrf-token", "storefront.session-token")).toBe(false);
    expect(isSessionCookie("seller.session-token", "storefront.session-token")).toBe(false);
  });
});
