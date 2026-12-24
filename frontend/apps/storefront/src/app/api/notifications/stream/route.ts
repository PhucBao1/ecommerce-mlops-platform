import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { notificationUrl } from "@/lib/notifications";

/** SSE: chuyển nguyên luồng của notification. Đóng tab thì `req.signal` đóng luôn kết nối phía sau. */
export const GET = withAuth(APP, async (req, token) => {
  const upstream = await fetch(`${notificationUrl()}/v1/notifications/stream`, {
    headers: { Authorization: `Bearer ${token}` }, signal: req.signal, cache: "no-store",
  }).catch(() => null);
  return new Response(upstream?.body ?? null, {
    status: upstream?.status ?? 502,
    headers: { "Content-Type": upstream?.headers.get("Content-Type") ?? "text/plain", "Cache-Control": "no-cache, no-transform" },
  });
});
