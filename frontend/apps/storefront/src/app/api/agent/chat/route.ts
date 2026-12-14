import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";

/**
 * AgentPanel → agent_api /chat/stream (frontend-foundation mục 4.5). Token của user
 * có aud agent-buyer; agent lấy danh tính từ `sub`, body chỉ có câu hỏi.
 */
export const POST = withAuth(APP, async (req, token) => {
  const body = (await req.json().catch(() => null)) as { message?: unknown } | null;
  const message = typeof body?.message === "string" ? body.message.slice(0, 2000) : "";
  if (!message.trim()) return NextResponse.json({ code: "INVALID_BODY" }, { status: 400 });

  const upstream = await fetch(`${process.env.AGENT_URL ?? "http://agent-api:8003"}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ message }),
    signal: req.signal,
  }).catch(() => null);
  if (!upstream?.ok || !upstream.body) {
    return NextResponse.json({ code: "AGENT_UNAVAILABLE" }, { status: 502 });
  }
  return new Response(upstream.body, {
    headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache, no-transform" },
  });
});
