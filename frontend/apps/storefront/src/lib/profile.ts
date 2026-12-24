import type { Address, Consents, UserProfile } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";
import { identity } from "@/lib/agent";

/** BFF → identity (DNS nội bộ trong compose) bằng token trong phiên. */
export async function getMyProfile(): Promise<UserProfile | null> {
  const token = await getAccessToken(APP);
  if (!token) return null;
  const { data } = await identity(token).GET("/v1/users/me");
  return data ?? null;
}

/** Sổ địa chỉ và đồng ý theo mục đích, cho trang tài khoản và trang thanh toán. */
export async function getMyAddresses(): Promise<Address[]> {
  const token = await getAccessToken(APP);
  if (!token) return [];
  const { data } = await identity(token).GET("/v1/users/me/addresses");
  return data?.items ?? [];
}

export async function getMyConsents(): Promise<Consents | null> {
  const token = await getAccessToken(APP);
  if (!token) return null;
  const { data } = await identity(token).GET("/v1/users/me/consents");
  return data ?? null;
}
