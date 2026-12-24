import { NextResponse } from "next/server";

import { identityClient } from "@ecom/api-client";
import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";

const identityUrl = () => process.env.IDENTITY_URL ?? "http://identity:8000";

/** BFF: trình duyệt gọi cùng origin, token chỉ nằm phía server. */
export const GET = withAuth(APP, async (_req, token) => {
  const { data, error, response } = await identityClient(identityUrl(), token).GET("/v1/users/me");
  // openapi-fetch đã đọc body lỗi vào `error` — chuyển nguyên mã và nội dung lỗi của identity
  return NextResponse.json(data ?? error, { status: response.status });
});

export const PATCH = withAuth(APP, async (req, token) => {
  const body = await req.json().catch(() => null);
  if (!body || typeof body !== "object") {
    return NextResponse.json({ code: "INVALID_BODY" }, { status: 400 });
  }
  // Chuyển nguyên body: identity tự kiểm (extra="forbid", user_id → 400)
  const { data, error, response } = await identityClient(identityUrl(), token).PATCH("/v1/users/me", { body });
  // openapi-fetch đã đọc body lỗi vào `error` — chuyển nguyên mã và nội dung lỗi của identity
  return NextResponse.json(data ?? error, { status: response.status });
});
