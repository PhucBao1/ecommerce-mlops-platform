import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { identity, invalid, readBody } from "@/lib/agent";

export const PUT = withAuth(APP, async (req, token) => {
  const { agent_memory } = await readBody<{ agent_memory: boolean }>(req);
  if (typeof agent_memory !== "boolean") return invalid();
  const { data, error, response } = await identity(token).PUT("/v1/users/me/consents", { body: { purpose: "agent_memory", granted: agent_memory } });
  return NextResponse.json(data ?? error, { status: response.status });
});
