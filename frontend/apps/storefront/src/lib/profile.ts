import { identityClient, type UserProfile } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";

/** BFF → identity (DNS nội bộ trong compose) bằng token trong phiên. */
export async function getMyProfile(): Promise<UserProfile | null> {
  const token = await getAccessToken(APP);
  if (!token) return null;
  const { data } = await identityClient(process.env.IDENTITY_URL ?? "http://identity:8000", token).GET(
    "/v1/users/me",
  );
  return data ?? null;
}
