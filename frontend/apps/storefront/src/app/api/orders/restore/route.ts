import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { userClient } from "@/lib/shop";

/** "Thanh toán lại": đưa hàng của đơn đã hủy về giỏ (US-1.10 AC1). */
export const POST = withAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as { order_id?: unknown } | null;
  if (typeof body?.order_id !== "string") return NextResponse.json({ code: "INVALID_REQUEST" }, { status: 400 });
  const { data, error, response } = await userClient(token).POST("/v1/carts/me:restore", { body: { order_id: body.order_id } });
  return NextResponse.json(data ?? error, { status: response.status });
});
