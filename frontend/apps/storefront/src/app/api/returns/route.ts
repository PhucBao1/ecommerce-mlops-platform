import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { userClient } from "@/lib/shop";

const ACTIONS = { cancel: "/v1/returns/{return_id}:cancel", send: "/v1/returns/{return_id}:send", escalate: "/v1/returns/{return_id}:escalate" } as const;

/** `{order_id, request}` tạo yêu cầu trả; `{return_id, action}` đổi trạng thái một yêu cầu. */
export const POST = withAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as { order_id?: unknown; request?: unknown; return_id?: unknown; action?: unknown } | null;
  const header = { "Idempotency-Key": req.headers.get("idempotency-key") ?? "" };
  const client = userClient(token);
  if (typeof body?.order_id === "string" && body.request) {
    const { data, error, response } = await client.POST("/v1/orders/{order_id}/returns", {
      params: { path: { order_id: body.order_id }, header }, body: body.request as never });
    return NextResponse.json(data ?? error, { status: response.status });
  }
  if (typeof body?.return_id === "string" && typeof body.action === "string" && Object.hasOwn(ACTIONS, body.action)) {
    const { data, error, response } = await client.POST(ACTIONS[body.action as keyof typeof ACTIONS], {
      params: { path: { return_id: body.return_id }, header } });
    return NextResponse.json(data ?? error, { status: response.status });
  }
  return NextResponse.json({ code: "INVALID_REQUEST" }, { status: 400 });
});
