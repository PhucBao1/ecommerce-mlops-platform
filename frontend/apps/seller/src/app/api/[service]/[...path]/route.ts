import { NextResponse, type NextRequest } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { SERVICES } from "@/lib/api";

/**
 * BFF cho thao tác từ trình duyệt: `/api/catalog/products/…` → `catalog /v1/seller/products/…`. Chỉ tới được `/v1/seller/*`;
 * service tự kiểm vai trò và shop từ token.
 */
const forward = withAuth(APP, async (req: NextRequest, token) => {
  const [service, ...path] = req.nextUrl.pathname.split("/").slice(2).map(decodeURIComponent);
  const base = Object.hasOwn(SERVICES, service ?? "") ? SERVICES[service as keyof typeof SERVICES]() : null;
  if (!base || path.length === 0 || path.some((p) => !/^[\w:-]+$/.test(p))) {
    return NextResponse.json({ code: "NOT_FOUND" }, { status: 404 });
  }
  const key = req.headers.get("idempotency-key");
  const res = await fetch(`${base}/v1/seller/${path.join("/")}${req.nextUrl.search}`, {
    method: req.method,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(key ? { "Idempotency-Key": key } : {}) },
    body: req.method === "GET" ? undefined : await req.text(),
    cache: "no-store",
  });
  return new NextResponse((await res.text()) || null, { status: res.status, headers: { "Content-Type": "application/json" } });
});

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
