"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { buttonClass, formatCents } from "@ecom/ui";

import { problemText, send } from "@/lib/post";

import type { LimitOptions, PurchaseLimit } from "./types";

const MAX_TOTAL = 1000; // USD, trần của identity
const HOURS = { 24: "24 giờ", 72: "3 ngày", 168: "7 ngày" } as const;
const field = "mt-1 w-full rounded-ui border border-border bg-bg px-3 py-1.5 text-sm";

/** Hạn mức đang có hiệu lực, luôn hiện khi trợ lý được phép tự mua (US-2.5, US-2.6). */
export function MandateCard({ limit, onStop }: { limit: PurchaseLimit | null; onStop: () => Promise<string | null> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <section aria-label="Hạn mức mua" className="border-b border-border bg-surface px-4 py-3 text-sm">
      <div className="flex items-start justify-between gap-3">
        {limit ? (
          <p>
            Còn <strong>{limit.orders_left} đơn</strong>, mỗi đơn tối đa <strong>{formatCents(Math.min(limit.max_order_cents, limit.left_cents))}</strong>.
            <span className="block text-muted">
              {limit.categories?.join(", ") ?? "Mọi danh mục"}. {limit.address ? `Giao tới ${limit.address}.` : "Địa chỉ giao đã bị xóa, hãy tạo hạn mức mới."}
              {" "}Hết hạn {new Date(limit.expires_at).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" })}.
            </span>
          </p>
        ) : (
          <p>Không còn hạn mức nào. Trợ lý chưa đặt được đơn tới khi bạn tạo hạn mức mới.</p>
        )}
        <button type="button" disabled={busy} className={`shrink-0 ${buttonClass.secondary}`} onClick={async () => {
          setBusy(true);
          setError(await onStop());
          setBusy(false);
        }}>
          Dừng quyền mua
        </button>
      </div>
      {error ? <p role="alert" className="mt-1 text-danger">{error}</p> : null}
    </section>
  );
}

/** Khách tự đặt hạn mức; chưa bấm nút thì chưa có gì thay đổi. */
export function LimitForm({ options, onSaved }: { options: LimitOptions; onSaved: () => void }) {
  const [amount, setAmount] = useState("25");
  const [orders, setOrders] = useState(1);
  const [category, setCategory] = useState("");
  const [address, setAddress] = useState(options.addresses.find((a) => a.is_default)?.id ?? options.addresses[0]?.id ?? "");
  const [hours, setHours] = useState(24);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cents = Math.round(Number(amount.replace(",", ".")) * 100);
  const valid = Number.isFinite(cents) && cents > 0 && cents * orders <= MAX_TOTAL * 100;

  if (options.addresses.length === 0) {
    return (
      <p className="mt-3">
        Trợ lý cần biết giao tới đâu. <Link href="/account" className="text-accent underline">Thêm địa chỉ vào sổ địa chỉ</Link> rồi quay lại đây.
      </p>
    );
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!valid) return setError(`Nhập số tiền lớn hơn 0; tổng các đơn không quá $${MAX_TOTAL}.`);
    setBusy(true);
    setError(null);
    const result = await send("PUT", "/api/agent/limits", {
      expires_in_hours: hours,
      constraints: { max_orders: orders, max_order_cents: cents, max_total_cents: cents * orders,
        category_ids: category ? [category] : null, ship_to_address_id: address },
    });
    setBusy(false);
    if (result.ok) onSaved();
    else setError(problemText(result.problem));
  }

  return (
    <form onSubmit={save} noValidate className="mt-3 space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <label>Tối đa mỗi đơn ($)<input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} className={field} /></label>
        <label>Số đơn
          <select value={orders} onChange={(e) => setOrders(Number(e.target.value))} className={field}>
            {[1, 2, 3, 5].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
      </div>
      <label className="block">Danh mục được mua
        <select value={category} onChange={(e) => setCategory(e.target.value)} className={field}>
          <option value="">Mọi danh mục</option>
          {options.categories.map((c) => <option key={c.id} value={c.id}>{c.level > 0 ? "– " : ""}{c.name}</option>)}
        </select>
      </label>
      <div className="grid grid-cols-2 gap-3">
        <label>Giao tới
          <select value={address} onChange={(e) => setAddress(e.target.value)} className={field}>
            {options.addresses.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
          </select>
        </label>
        <label>Hiệu lực
          <select value={hours} onChange={(e) => setHours(Number(e.target.value))} className={field}>
            {Object.entries(HOURS).map(([h, text]) => <option key={h} value={h}>{text}</option>)}
          </select>
        </label>
      </div>
      <p className="text-muted">
        {valid ? `Trợ lý được đặt tối đa ${orders} đơn, tổng không quá ${formatCents(cents * orders)}. ` : ""}Bạn trả tiền khi nhận hàng và được báo ngay sau mỗi đơn.
      </p>
      <button type="submit" disabled={busy} className={buttonClass.primary}>Cho phép mua trong hạn mức</button>
      <p role="alert" className="text-danger">{error}</p>
    </form>
  );
}
