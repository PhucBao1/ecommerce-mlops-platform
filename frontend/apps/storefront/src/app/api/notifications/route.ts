import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { notifications } from "@/lib/notifications";

export const GET = withAuth(APP, async (_req, token) => {
  const { data, error, response } = await notifications(token).GET("/v1/notifications", { params: { query: { page_size: 10 } } });
  return NextResponse.json(data ?? error, { status: response.status });
});

/** Đánh dấu đã đọc tất cả. */
export const POST = withAuth(APP, async (_req, token) => {
  const { response } = await notifications(token).POST("/v1/notifications:read_all");
  return NextResponse.json({}, { status: response.ok ? 200 : response.status });
});
