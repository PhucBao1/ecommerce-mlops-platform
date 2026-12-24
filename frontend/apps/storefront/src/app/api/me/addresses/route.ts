import { NextResponse } from "next/server";

import type { AddressInput } from "@ecom/api-client";
import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { identity, invalid, isId, readBody } from "@/lib/agent";

export const POST = withAuth(APP, async (req, token) => {
  const { data, error, response } = await identity(token).POST("/v1/users/me/addresses", { body: (await readBody<AddressInput>(req)) as AddressInput });
  return NextResponse.json(data ?? error, { status: response.status });
});

/** Đặt làm địa chỉ mặc định. */
export const PATCH = withAuth(APP, async (req, token) => {
  const { id } = await readBody<{ id: string }>(req);
  if (!isId(id, "adr")) return invalid();
  const { data, error, response } = await identity(token).POST("/v1/users/me/addresses/{address_id}:make_default", { params: { path: { address_id: id } } });
  return NextResponse.json(data ?? error, { status: response.status });
});

export const DELETE = withAuth(APP, async (req, token) => {
  const { id } = await readBody<{ id: string }>(req);
  if (!isId(id, "adr")) return invalid();
  const { error, response } = await identity(token).DELETE("/v1/users/me/addresses/{address_id}", { params: { path: { address_id: id } } });
  return error ? NextResponse.json(error, { status: response.status }) : NextResponse.json({});
});
