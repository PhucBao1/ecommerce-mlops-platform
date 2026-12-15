/**
 * Client TS sinh từ docs/reference/openapi/*.json (`pnpm gen:api`). Chỉ dùng phía
 * server (BFF): baseUrl là địa chỉ nội bộ của service, token lấy từ phiên.
 */
import createClient from "openapi-fetch";

import type { components, paths as IdentityPaths } from "./generated/identity";

export type UserProfile = components["schemas"]["UserProfile"];
export type UserProfilePatch = components["schemas"]["UserProfilePatch"];

export function identityClient(baseUrl: string, accessToken: string) {
  return createClient<IdentityPaths>({
    baseUrl,
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
}
