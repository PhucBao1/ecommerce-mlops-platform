import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { agent, invalid, isId, readBody } from "@/lib/agent";

export const POST = withAuth(APP, async (req, token) => {
  const { message_id, helpful } = await readBody<{ message_id: string; helpful: boolean }>(req);
  if (!isId(message_id, "msg") || typeof helpful !== "boolean") return invalid();
  const { error, response } = await agent(token).POST("/v1/feedback", { body: { message_id, helpful } });
  return error ? NextResponse.json(error, { status: response.status }) : NextResponse.json({});
});
