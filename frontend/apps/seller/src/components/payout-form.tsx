"use client";

import { useState } from "react";

import { buttonClass, formatCents } from "@ecom/ui";

import { parseUsd } from "@/lib/labels";
import { useSend } from "@/lib/use-send";

import { inputClass } from "./parts";

export function PayoutForm({ availableCents }: { availableCents: number }) {
  const { busy, error, run } = useSend();
  const [text, setText] = useState(availableCents > 0 ? (availableCents / 100).toFixed(2) : "");
  const cents = parseUsd(text);
  return (
    <form className="mt-5 flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (cents) void run("POST", "/api/payments/payouts", { amount_cents: cents });
      }}>
      <div>
        <label htmlFor="amount" className="block text-sm font-medium">Số tiền muốn rút (USD)</label>
        <input id="amount" inputMode="decimal" value={text} disabled={availableCents <= 0} onChange={(e) => setText(e.target.value)} className={`${inputClass} mt-1 max-w-44`} />
      </div>
      <button disabled={busy || !cents || cents > availableCents} className={buttonClass.primary}>
        {busy ? "Đang rút…" : cents ? `Rút ${formatCents(cents)}` : "Rút tiền"}
      </button>
      {cents && cents > availableCents ? <p className="basis-full text-sm text-muted">Nhiều hơn số có thể rút.</p> : null}
      {error ? <p role="alert" className="basis-full text-sm text-danger">{error}</p> : null}
    </form>
  );
}
