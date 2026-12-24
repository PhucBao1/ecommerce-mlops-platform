"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { CartLine } from "@ecom/api-client";
import { getTracker } from "@ecom/tracking";
import { formatCents } from "@ecom/ui";

import { lineIssue } from "@/lib/orders";
import { problemText, send } from "@/lib/post";

export function CartLines({ lines }: { lines: CartLine[] }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, startRefresh] = useTransition();

  async function change(line: CartLine, quantity: number) {
    setBusy(line.variant_id);
    setError(null);
    const result = await send(quantity === 0 ? "DELETE" : "PATCH", "/api/cart/items", { variant_id: line.variant_id, quantity });
    setBusy(null);
    if (!result.ok) {
      setError(problemText(result.problem));
      return;
    }
    if (quantity < line.quantity) {
      getTracker().track("track.cart_item.removed.v1", { variant_id: line.variant_id, quantity: line.quantity - quantity });
    }
    startRefresh(() => router.refresh());
  }

  return (
    <>
      <p role="alert" className="text-sm text-danger">{error}</p>
      <ul className="divide-y divide-border">
        {lines.map((line) => {
          const issue = lineIssue(line);
          const disabled = busy === line.variant_id || refreshing;
          return (
            <li key={line.variant_id} className="flex gap-4 py-4">
              <span className="block size-20 shrink-0 rounded-ui border border-border bg-white p-1">
                {/* eslint-disable-next-line @next/next/no-img-element -- ảnh nhỏ từ CDN, không qua bộ tối ưu */}
                {line.thumbnail_url ? <img src={line.thumbnail_url} alt="" className="size-full object-contain" /> : null}
              </span>
              <div className="min-w-0 flex-1">
                {line.product_id ? (
                  <Link href={`/p/${line.product_id}`} lang="en" className="line-clamp-2 text-sm hover:underline">{line.title}</Link>
                ) : (
                  <p className="text-sm text-muted">{line.title}</p>
                )}
                <p className="mt-1 text-sm text-muted">{formatCents(line.unit_price_cents)}</p>
                {issue ? <p className="mt-1 text-sm font-medium text-danger">{issue}</p> : null}
                <div className="mt-2 flex items-center gap-4 text-sm">
                  <label>
                    <span className="sr-only">Số lượng của {line.title}</span>
                    <select value={line.quantity} disabled={disabled} onChange={(e) => change(line, Number(e.target.value))}
                      className="rounded-ui border border-border bg-surface px-2 py-1">
                      {Array.from({ length: Math.max(line.available, line.quantity) }, (_, i) => <option key={i + 1}>{i + 1}</option>)}
                    </select>
                  </label>
                  <button type="button" disabled={disabled} onClick={() => change(line, 0)} className="text-muted underline hover:text-fg">
                    Xóa<span className="sr-only"> {line.title}</span>
                  </button>
                </div>
              </div>
              <p className="shrink-0 font-semibold">{formatCents(line.line_total_cents)}</p>
            </li>
          );
        })}
      </ul>
    </>
  );
}
