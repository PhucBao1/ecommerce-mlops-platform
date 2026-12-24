import { NextResponse } from "next/server";

import type { MandateConstraints } from "@ecom/api-client";
import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import type { LimitOptions, PurchaseLimit } from "@/components/agent/types";
import { identity, readBody } from "@/lib/agent";
import { categoryName, getCategories } from "@/lib/catalog";

/** Hạn mức đang có hiệu lực (null nếu không có) và dữ liệu để soạn hạn mức mới. */
export const GET = withAuth(APP, async (_req, token) => {
  const api = identity(token);
  const [mandates, addresses, categories] = await Promise.all([
    api.GET("/v1/users/me/mandates"), api.GET("/v1/users/me/addresses"), getCategories(1).catch(() => [])]);
  if (!mandates.data || !addresses.data) {
    return NextResponse.json(mandates.error ?? addresses.error, { status: mandates.data ? addresses.response.status : mandates.response.status });
  }
  const live = mandates.data.items.find((m) => m.kind === "open" && m.status === "APPROVED");
  const rules = live?.constraints;
  const limit: PurchaseLimit | null = live && rules ? {
    max_order_cents: rules.max_order_cents,
    left_cents: rules.max_total_cents - live.used_cents,
    orders_left: (rules.max_orders ?? 1) - live.used_orders,
    categories: rules.category_ids?.map((id) => categoryName(categories.find((c) => c.id === id) ?? { name: id, name_vi: null })) ?? null,
    address: addresses.data.items.find((a) => a.id === rules.ship_to_address_id)?.label ?? null,
    expires_at: live.expires_at,
  } : null;
  const options: LimitOptions = {
    categories: categories.map((c) => ({ id: c.id, name: categoryName(c), level: c.level })),
    addresses: addresses.data.items.map((a) => ({ id: a.id, label: a.label, is_default: a.is_default })),
  };
  return NextResponse.json({ limit, options });
});

/**
 * Khách bấm "Cho phép mua": bật chế độ 4, tạo rồi duyệt hạn mức. Hỏng giữa chừng thì chế độ 4 không có hạn mức
 * nào, tức là trợ lý chưa đặt được đơn.
 */
export const PUT = withAuth(APP, async (req, token) => {
  const api = identity(token);
  const { constraints, expires_in_hours } = (await readBody<{ constraints: MandateConstraints; expires_in_hours: number }>(req)) as {
    constraints: MandateConstraints; expires_in_hours: number;
  };
  const delegation = await api.POST("/v1/users/me/delegations", {
    body: { agent: "agent-buyer", mode: 4, expires_in_hours, max_order_cents: constraints?.max_order_cents, max_total_cents: constraints?.max_total_cents },
  });
  if (delegation.error) return NextResponse.json(delegation.error, { status: delegation.response.status });
  const mandate = await api.POST("/v1/mandates/open", { body: { constraints } });
  if (!mandate.data) return NextResponse.json(mandate.error, { status: mandate.response.status });
  const approved = await api.POST("/v1/mandates/{mandate_id}:approve", { params: { path: { mandate_id: mandate.data.id } } });
  return approved.data ? NextResponse.json({ mode: 4 }) : NextResponse.json(approved.error, { status: approved.response.status });
});
