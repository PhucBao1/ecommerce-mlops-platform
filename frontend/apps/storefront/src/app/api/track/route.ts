import { NextResponse } from "next/server";

import { trackingClient, type TrackBatch } from "@ecom/api-client";
import { withOptionalAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { VISITOR_COOKIE } from "@/lib/visitor";

const trackingUrl = () => process.env.TRACKING_URL ?? "http://tracking-ingest:8000";

/**
 * BFF cho `@ecom/tracking` (US-0.9): chuyển lô event tới tracking-ingest. Có phiên thì đính token
 * để `user_id` lấy từ JWT; khách chưa đăng nhập vẫn được ghi theo `session_id`.
 */
export const POST = withOptionalAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as TrackBatch | null;
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return NextResponse.json({ code: "INVALID_BODY" }, { status: 400 });
  }
  // Chuyển nguyên body: tracking-ingest tự kiểm (extra="forbid", user_id trong body → 422)
  const { data, error, response } = await trackingClient(trackingUrl(), token, req.cookies.get(VISITOR_COOKIE)?.value).POST("/v1/track", { body });
  return NextResponse.json(data ?? error, { status: response.status });
});
