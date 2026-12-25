"use client";

import { useState } from "react";

import { buttonClass, formatCents } from "@ecom/ui";

import { parseUsd } from "@/lib/labels";
import { useSend } from "@/lib/use-send";

import { inputClass } from "./parts";

export function PriceForm({ variantId, revision, priceCents }: { variantId: string; revision: number; priceCents: number }) {
  const { busy, problem, error, run } = useSend();
  const [text, setText] = useState((priceCents / 100).toFixed(2));
  const cents = parseUsd(text);
  const range = problem?.errors?.[0] as { min?: number; max?: number } | undefined;
  return (
    <form className="mt-6 max-w-2xl rounded-ui border border-border p-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (cents) void run("PATCH", `/api/catalog/variants/${variantId}/price`, { price_cents: cents, revision });
      }}>
      <label htmlFor="price" className="text-sm font-medium">Giá bán (USD)</label>
      <div className="mt-1 flex gap-2">
        <input id="price" inputMode="decimal" value={text} onChange={(e) => setText(e.target.value)} className={`${inputClass} max-w-36`} />
        <button disabled={busy || !cents || cents === priceCents} className={buttonClass.primary}>{busy ? "Đang lưu…" : "Đổi giá"}</button>
      </div>
      <p className="mt-2 text-sm text-muted">Mỗi lần đổi tối đa 50% so với giá hiện tại. Hoàn tác được ở Lịch sử thay đổi.</p>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-danger">
          {error}{range?.min && range.max ? `: từ ${formatCents(range.min)} tới ${formatCents(range.max)}` : ""}
        </p>
      ) : null}
    </form>
  );
}
