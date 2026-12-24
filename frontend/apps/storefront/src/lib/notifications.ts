import "server-only";

import { notificationClient, type NotificationPreference } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";

export const notificationUrl = () => process.env.NOTIFICATION_URL ?? "http://notification:8000";
export const notifications = (token: string) => notificationClient(notificationUrl(), token);

/** Null khi notification không trả lời: trang tài khoản vẫn mở được. */
export async function getNotificationPreferences(): Promise<NotificationPreference[] | null> {
  const token = await getAccessToken(APP);
  if (!token) return null;
  try {
    const { data } = await notifications(token).GET("/v1/notifications/preferences");
    return data?.items ?? null;
  } catch {
    return null;
  }
}
