import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { identity, invalid, readBody } from "@/lib/agent";

/** Không có ủy quyền nghĩa là chế độ 1 (US-2.1 AC1). */
export const GET = withAuth(APP, async (_req, token) => {
  const { data, error, response } = await identity(token).GET("/v1/users/me/delegations");
  if (!data) return NextResponse.json(error, { status: response.status });
  return NextResponse.json({ mode: data.items[0]?.mode ?? 1 });
});

export const PUT = withAuth(APP, async (req, token) => {
  const { mode } = await readBody<{ mode: number }>(req);
  if (mode !== 1 && mode !== 2 && mode !== 3) return invalid();
  const { error, response } = await identity(token).POST("/v1/users/me/delegations", { body: { agent: "agent-buyer", mode } });
  return error ? NextResponse.json(error, { status: response.status }) : NextResponse.json({ mode });
});
