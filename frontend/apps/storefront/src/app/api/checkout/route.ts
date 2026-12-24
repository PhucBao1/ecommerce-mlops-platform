import { NextResponse } from "next/server";

import type { CheckoutRequest } from "@ecom/api-client";
import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { userClient } from "@/lib/shop";

export const POST = withAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as CheckoutRequest | null;
  const key = req.headers.get("idempotency-key") ?? "";
  if (!body) return NextResponse.json({ code: "INVALID_REQUEST" }, { status: 400 });
  // Khóa do server sinh khi mở trang checkout; bấm hai lần hay gửi lại vẫn là một đơn (US-1.9)
  const { data, error, response } = await userClient(token).POST("/v1/checkout", {
    params: { header: { "Idempotency-Key": key } },
    body,
  });
  return NextResponse.json(data ?? error, { status: response.status });
});
