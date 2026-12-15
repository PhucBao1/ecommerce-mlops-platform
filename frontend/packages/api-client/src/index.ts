/**
 * Client TS sinh từ docs/reference/openapi/*.json (`pnpm gen:api`). Chỉ dùng phía
 * server (BFF): baseUrl là địa chỉ nội bộ của service, token lấy từ phiên.
 */
import createClient from "openapi-fetch";

import type { components, paths as IdentityPaths } from "./generated/identity";
import type { components as TrackingComponents, paths as TrackingPaths } from "./generated/tracking-ingest";

export type UserProfile = components["schemas"]["UserProfile"];
export type UserProfilePatch = components["schemas"]["UserProfilePatch"];

export function identityClient(baseUrl: string, accessToken: string) {
  return createClient<IdentityPaths>({
    baseUrl,
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
}

export type TrackBatch = TrackingComponents["schemas"]["TrackBatch"];
export type TrackResult = TrackingComponents["schemas"]["TrackResult"];

/** tracking-ingest nhận cả khách chưa đăng nhập: không có token thì không gửi Authorization. */
export function trackingClient(baseUrl: string, accessToken: string | null) {
  return createClient<TrackingPaths>({
    baseUrl,
    headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    cache: "no-store",
  });
}
