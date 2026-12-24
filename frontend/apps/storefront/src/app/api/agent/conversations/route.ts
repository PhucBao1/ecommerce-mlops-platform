import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { agent, invalid, isId } from "@/lib/agent";

export const POST = withAuth(APP, async (_req, token) => {
  const { data, error, response } = await agent(token).POST("/v1/conversations", { body: { persona: "buyer" } });
  return NextResponse.json(data ?? error, { status: response.status });
});

/** Mở lại cuộc trò chuyện cũ. Của người khác hoặc đã xóa → 404 (US-2.9). */
export const GET = withAuth(APP, async (req, token) => {
  const id = req.nextUrl.searchParams.get("id");
  if (!isId(id, "cnv")) return invalid();
  const { data, error, response } = await agent(token).GET("/v1/conversations/{conversation_id}", { params: { path: { conversation_id: id } } });
  return NextResponse.json(data ?? error, { status: response.status });
});

export const DELETE = withAuth(APP, async (req, token) => {
  const id = req.nextUrl.searchParams.get("id");
  if (!isId(id, "cnv")) return invalid();
  const { error, response } = await agent(token).DELETE("/v1/conversations/{conversation_id}", { params: { path: { conversation_id: id } } });
  return error ? NextResponse.json(error, { status: response.status }) : new Response(null, { status: 204 });
});
