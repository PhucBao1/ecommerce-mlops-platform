"use client";

import { useState } from "react";

import { buttonClass } from "@ecom/ui";

import { ADJUST_REASONS, REASON } from "@/lib/labels";
import { useSend } from "@/lib/use-send";

import { fieldClass } from "./parts";

/** Nhập hàng: số cộng thêm. Hàng hỏng: số bớt đi. Đếm lại: số chênh, âm hoặc dương. */
export function AdjustForm({ variantId, title }: { variantId: string; title: string }) {
  const { busy, error, run } = useSend();
  const [reason, setReason] = useState("restock");
  const [text, setText] = useState("");
  const typed = /^-?\d{1,5}$/.test(text.trim()) ? Number(text) : 0;
  const quantity = reason === "damaged" ? -Math.abs(typed) : typed;
  const valid = quantity !== 0 && !(reason === "restock" && quantity < 0);
  return (
    <form className="w-max"
      onSubmit={async (e) => {
        e.preventDefault();
        if (valid && (await run("POST", `/api/orders/stock/${variantId}:adjust`, { quantity, reason }))) setText("");
      }}>
      <div className="flex items-center gap-2">
        <select aria-label={`Lý do, ${title}`} value={reason} onChange={(e) => setReason(e.target.value)} className={fieldClass}>
          {ADJUST_REASONS.map((k) => <option key={k} value={k}>{REASON[k]}</option>)}
        </select>
        <input aria-label={`Số lượng, ${title}`} inputMode="numeric" value={text} onChange={(e) => setText(e.target.value)}
          placeholder={reason === "correction" ? "+/−" : "Số"} className={`${fieldClass} w-16`} />
        <button disabled={busy || !valid} aria-label={`Lưu tồn kho, ${title}`} className={buttonClass.secondary}>{busy ? "Đang lưu…" : "Lưu"}</button>
      </div>
      {error ? <p role="alert" className="mt-1 max-w-64 text-danger">{error}</p> : null}
    </form>
  );
}
