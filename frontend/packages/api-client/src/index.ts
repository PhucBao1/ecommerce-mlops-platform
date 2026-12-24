/**
 * Client TS sinh từ docs/reference/openapi/*.json (`pnpm gen:api`). Chỉ dùng phía
 * server (BFF): baseUrl là địa chỉ nội bộ của service, token lấy từ phiên.
 */
import createClient from "openapi-fetch";

import type { components as CatalogComponents, paths as CatalogPaths } from "./generated/catalog";
import type { components, paths as IdentityPaths } from "./generated/identity";
import type { components as SearchComponents, paths as SearchPaths } from "./generated/search";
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

export type ProductSummary = CatalogComponents["schemas"]["ProductSummary"];
export type ProductDetail = CatalogComponents["schemas"]["ProductDetail"];
export type CategoryNode = CatalogComponents["schemas"]["CategoryNode"];

/** Catalog là dữ liệu công khai: không cần token, cache phía server `revalidate` giây. */
export function catalogClient(baseUrl: string, revalidate = 60) {
  return createClient<CatalogPaths>({
    baseUrl,
    fetch: (request: Request) => fetch(request, { next: { revalidate } } as RequestInit),
  });
}

export type SearchResponse = SearchComponents["schemas"]["SearchResponse"];
export type SearchItem = SearchComponents["schemas"]["SearchItem"];

/** Tìm kiếm công khai. `sessionId` để nối event kết quả với hành vi trong phiên. */
export function searchClient(baseUrl: string, sessionId?: string) {
  return createClient<SearchPaths>({
    baseUrl,
    headers: sessionId ? { "X-Session-Id": sessionId } : {},
    cache: "no-store",
  });
}
