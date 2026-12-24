import { NextResponse } from "next/server";

import { withOptionalAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { cartWriter } from "@/lib/shop";

type Body = { variant_id?: unknown; quantity?: unknown };

const invalid = () => NextResponse.json({ code: "INVALID_REQUEST", detail: "Yêu cầu không hợp lệ" }, { status: 400 });

async function read(req: Request): Promise<{ variant_id: string; quantity: number } | null> {
  const body = (await req.json().catch(() => null)) as Body | null;
  if (typeof body?.variant_id !== "string") return null;
  // Số lượng do cart-order kiểm (1–10)
  return { variant_id: body.variant_id, quantity: (body.quantity ?? 1) as number };
}

export const POST = withOptionalAuth(APP, async (req, token) => {
  const body = await read(req);
  if (!body) return invalid();
  const { client, respond } = await cartWriter(token);
  const { data, error, response } = await client.POST("/v1/carts/me/items", { body });
  return respond(data ?? error, response.status);
});

export const PATCH = withOptionalAuth(APP, async (req, token) => {
  const body = await read(req);
  if (!body) return invalid();
  const { client, respond } = await cartWriter(token);
  const { data, error, response } = await client.PATCH("/v1/carts/me/items/{variant_id}", {
    params: { path: { variant_id: body.variant_id } },
    body: { quantity: body.quantity },
  });
  return respond(data ?? error, response.status);
});

export const DELETE = withOptionalAuth(APP, async (req, token) => {
  const body = await read(req);
  if (!body) return invalid();
  const { client, respond } = await cartWriter(token);
  const { data, error, response } = await client.DELETE("/v1/carts/me/items/{variant_id}", {
    params: { path: { variant_id: body.variant_id } },
  });
  return respond(data ?? error, response.status);
});
