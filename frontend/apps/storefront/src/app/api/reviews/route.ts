import { NextResponse } from "next/server";

import type { ReviewCreate } from "@ecom/api-client";
import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { reviews } from "@/lib/reviews";

export const POST = withAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as ReviewCreate | null;
  if (!body || typeof body !== "object") return NextResponse.json({ code: "INVALID_REQUEST" }, { status: 400 });
  // Chuyển nguyên body: service review tự kiểm đơn hàng, số sao và nội dung
  const { data, error, response } = await reviews(token).POST("/v1/reviews", { body });
  return NextResponse.json(data ?? error, { status: response.status });
});
