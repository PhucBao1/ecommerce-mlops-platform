"use client";

import { useState } from "react";

import type { CheckoutPreview } from "@ecom/api-client";
import { buttonClass, formatCents } from "@ecom/ui";

import { problemText, send } from "@/lib/post";

export type AppliedCoupon = CheckoutPreview & { code: string };

export function CouponField({ applied, onChange }: { applied: AppliedCoupon | null; onChange: (coupon: AppliedCoupon | null) => void }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function apply() {
    const wanted = code.trim().toUpperCase();
    if (!wanted || busy) return;
    setBusy(true);
    const result = await send<CheckoutPreview>("POST", "/api/checkout/preview", { coupon_code: wanted });
    setBusy(false);
    if (result.ok) onChange({ ...result.data, code: wanted });
    const min = (result.ok ? undefined : result.problem.errors?.[0]) as { min?: number } | undefined;
    setError(result.ok ? null : result.problem.code === "INVALID_REQUEST" ? "Mã gồm 4–20 chữ cái và số."
      : `${problemText(result.problem)}${min?.min ? `: từ ${formatCents(min.min)} hàng của shop` : ""}`);
  }

  if (applied) {
    return (
      <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-sm">
        <span>Mã {applied.code}{" "}
          <button type="button" className="text-muted underline" onClick={() => onChange(null)}>Bỏ mã</button>
        </span>
        <span className="text-success">{formatCents(-applied.discount_cents)}</span>
      </div>
    );
  }
  return (
    <div className="mt-4 border-t border-border pt-3 text-sm">
      <label htmlFor="coupon">Mã giảm giá</label>
      <div className="mt-1 flex gap-2">
        <input id="coupon" value={code} maxLength={20} autoComplete="off" onChange={(e) => setCode(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void apply(); } }}
          className="w-full min-w-0 rounded-ui border border-border bg-bg px-3 py-2 uppercase" />
        <button type="button" disabled={busy || !code.trim()} className={buttonClass.secondary} onClick={apply}>Áp dụng</button>
      </div>
      <p role="alert" className="mt-1 text-danger">{error}</p>
    </div>
  );
}
