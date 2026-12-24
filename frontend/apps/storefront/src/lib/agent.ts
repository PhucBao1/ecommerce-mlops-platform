import "server-only";

import { NextResponse } from "next/server";

import { agentClient, identityClient } from "@ecom/api-client";

const agentUrl = () => process.env.AGENT_URL ?? "http://agent-api:8003";

export const agent = (token: string) => agentClient(agentUrl(), token);
export const identity = (token: string) => identityClient(process.env.IDENTITY_URL ?? "http://identity:8000", token);

export const invalid = () => NextResponse.json({ code: "INVALID_REQUEST", detail: "Yêu cầu không hợp lệ" }, { status: 400 });

export async function readBody<T>(req: Request): Promise<Partial<Record<keyof T, unknown>>> {
  const body = await req.json().catch(() => null);
  return body && typeof body === "object" ? body : {};
}

/** Mã do server cấp, dùng trong đường dẫn nên phải đúng dạng. */
export const isId = (value: unknown, prefix: string): value is string =>
  typeof value === "string" && new RegExp(`^${prefix}_[0-9a-f]{32}$`).test(value);

/** Gọi một endpoint trả stream của agent và chuyển nguyên phản hồi (kể cả lỗi) về trình duyệt. */
export async function streamFromAgent(req: Request, token: string, path: string, body?: unknown): Promise<Response> {
  const upstream = await fetch(`${agentUrl()}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: req.signal, // khách đóng trang thì agent biết để nhắc duyệt sau
    cache: "no-store",
  }).catch(() => null);
  if (!upstream) {
    return NextResponse.json({ code: "AGENT_UNAVAILABLE", detail: "Trợ lý đang bận, bạn thử lại sau nhé." }, { status: 502 });
  }
  const headers = new Headers({ "Cache-Control": "no-cache, no-transform" });
  for (const name of ["Content-Type", "x-vercel-ai-ui-message-stream", "Retry-After"]) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(upstream.body, { status: upstream.status, headers });
}
