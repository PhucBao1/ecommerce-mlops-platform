"use client";

import { useState } from "react";

import { buttonClass } from "@ecom/ui";

import { parseUsd } from "@/lib/labels";
import { useSend } from "@/lib/use-send";

import { fieldClass } from "./parts";

const DAY_MS = 86_400_000;
const FIELD_ERROR: Record<string, string> = { code: "Mã gồm 4–20 chữ cái và số.", value: "Giảm từ 1% tới 90%.", ends_at: "Hạn dùng tối đa 180 ngày." };

export function CouponForm() {
  const { busy, problem, error, run } = useSend();
  const [form, setForm] = useState({ code: "", kind: "percent", value: "", min: "", max: "", days: "30", uses: "100" });
  // Giữ mốc lúc mở trang để gửi lại cùng nội dung vẫn là cùng một yêu cầu
  const [opened] = useState(() => Date.now());
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });
  const percent = form.kind === "percent";
  const value = percent ? Number(form.value) || null : parseUsd(form.value);
  const min = form.min ? parseUsd(form.min) : 0;
  const max = form.max ? parseUsd(form.max) : undefined;
  const tooSmall = !percent && !!value && min !== null && min <= value;
  const fieldError = problem?.code === "INVALID_REQUEST" ? FIELD_ERROR[problem.errors?.[0]?.field ?? ""] : undefined;
  const ready = form.code && value && min !== null && max !== null && Number(form.days) > 0 && Number(form.uses) > 0 && !tooSmall;
  const field = (id: keyof typeof form, label: string, width = "w-28") => (
    <div>
      <label htmlFor={`coupon-${id}`} className="block text-sm font-medium">{label}</label>
      <input id={`coupon-${id}`} value={form[id]} inputMode={id === "code" ? "text" : "decimal"} autoComplete="off" maxLength={20}
        onChange={(e) => set({ [id]: id === "code" ? e.target.value.toUpperCase() : e.target.value })} className={`${fieldClass} mt-1 ${width}`} />
    </div>
  );
  return (
    <form className="mt-5 flex flex-wrap items-end gap-3 rounded-ui border border-border p-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) void run("POST", "/api/orders/coupons", {
          code: form.code, kind: form.kind, value, min_order_cents: min, max_discount_cents: percent && max ? max : null,
          ends_at: new Date(opened + Number(form.days) * DAY_MS).toISOString(), max_redemptions: Number(form.uses) });
      }}>
      {field("code", "Mã", "w-40")}
      <div>
        <label htmlFor="coupon-kind" className="block text-sm font-medium">Kiểu giảm</label>
        <select id="coupon-kind" value={form.kind} onChange={(e) => set({ kind: e.target.value })} className={`${fieldClass} mt-1`}>
          <option value="percent">Phần trăm</option><option value="amount">Số tiền</option>
        </select>
      </div>
      {field("value", percent ? "Giảm (%)" : "Giảm (USD)")}
      {percent ? field("max", "Giảm tối đa (USD)", "w-36") : null}
      {field("min", "Đơn từ (USD)")}
      {field("days", "Số ngày", "w-20")}
      {field("uses", "Số lượt", "w-20")}
      <button disabled={busy || !ready} className={buttonClass.primary}>{busy ? "Đang lưu…" : "Tạo mã"}</button>
      {tooSmall ? <p className="basis-full text-sm text-muted">“Đơn từ” phải lớn hơn số tiền giảm.</p> : null}
      {error ? <p role="alert" className="basis-full text-sm text-danger">{fieldError ?? error}</p> : null}
    </form>
  );
}
