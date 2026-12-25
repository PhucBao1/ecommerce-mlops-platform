import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { userClient } from "@/lib/shop";

export const POST = withAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as { coupon_code?: unknown } | null;
  if (typeof body?.coupon_code !== "string") return NextResponse.json({ code: "INVALID_REQUEST" }, { status: 400 });
  const { data, error, response } = await userClient(token).POST("/v1/checkout:preview", { body: { coupon_code: body.coupon_code } });
  return NextResponse.json(data ?? error, { status: response.status });
});
