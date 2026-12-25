"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import type { OrderDetail, ReturnRequest } from "@ecom/api-client";
import { buttonClass, formatCents, formatTime, RETURN_REASON, RETURN_STATUS } from "@ecom/ui";

import { problemText, send } from "@/lib/post";

/** Cùng nội dung gửi lại dùng lại một Idempotency-Key. */
function useReturnRequest() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const last = useRef<{ request: string; key: string }>(undefined);
  async function run(body: unknown): Promise<boolean> {
    const request = JSON.stringify(body);
    if (last.current?.request !== request) last.current = { request, key: crypto.randomUUID() };
    setBusy(true);
    const result = await send("POST", "/api/returns", body, { "Idempotency-Key": last.current.key });
    setBusy(false);
    setError(result.ok ? null : problemText(result.problem));
    if (result.ok) {
      last.current = undefined;
      router.refresh();
    }
    return result.ok;
  }
  return { busy, error, run };
}

function ReturnCard({ item }: { item: ReturnRequest }) {
  const { busy, error, run } = useReturnRequest();
  const actions = ([
    ["send", "Tôi đã gửi hàng", item.status === "APPROVED"],
    ["escalate", "Khiếu nại lên sàn", item.status === "REJECTED" && !!item.deadline_at && new Date(item.deadline_at) > new Date()],
    ["cancel", "Rút yêu cầu", item.status === "REQUESTED" || item.status === "APPROVED"],
  ] as const).filter(([, , show]) => show);
  return (
    <li className="py-3">
      <div className="flex justify-between gap-4">
        <span className="font-medium">{RETURN_STATUS[item.status]}</span>
        <span className="shrink-0">Hoàn {formatCents(item.refund_cents)}</span>
      </div>
      <p className="mt-1 text-muted"><span lang="en">{item.items.map((i) => `${i.quantity} × ${i.title}`).join(" · ")}</span></p>
      <p className="mt-1 text-muted">{RETURN_REASON[item.reason]}{item.deadline_at && actions.length ? `. Hạn: ${formatTime(item.deadline_at)}` : ""}</p>
      {item.seller_note ? <p className="mt-1">Shop trả lời: {item.seller_note}</p> : null}
      {actions.length ? (
        <div className="mt-2 flex gap-2">
          {actions.map(([action, label]) => (
            <button key={action} type="button" disabled={busy} className={buttonClass[action === "cancel" ? "ghost" : "secondary"]}
              onClick={() => run({ return_id: item.id, action })}>{label}</button>
          ))}
        </div>
      ) : null}
      <p role="alert" className="text-danger">{error}</p>
    </li>
  );
}

function ReturnForm({ order, onDone }: { order: OrderDetail; onDone: () => void }) {
  const { busy, error, run } = useReturnRequest();
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [reason, setReason] = useState("");
  const [kind, setKind] = useState("RETURN");
  const [note, setNote] = useState("");
  const lines = order.returnable.map((r) => ({ ...r, title: order.items.find((i) => i.variant_id === r.variant_id)?.title ?? r.variant_id }));
  const items = Object.entries(quantities).filter(([, q]) => q > 0).map(([variant_id, quantity]) => ({ variant_id, quantity }));
  const field = "mt-1 w-full rounded-ui border border-border bg-bg px-3 py-2";
  return (
    <form className="mt-3 max-w-lg space-y-4 rounded-ui border border-border p-4 text-sm"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await run({ order_id: order.id, request: { items, kind, reason, note } })) onDone();
      }}>
      <fieldset>
        <legend className="font-medium">Món muốn trả</legend>
        {lines.map((l) => (
          <label key={l.variant_id} className="mt-2 flex items-center justify-between gap-4">
            <span lang="en" className="line-clamp-2">{l.title}</span>
            <select aria-label={`Số lượng trả, ${l.title}`} value={quantities[l.variant_id] ?? 0} className="rounded-ui border border-border bg-bg px-2 py-1"
              onChange={(e) => setQuantities({ ...quantities, [l.variant_id]: Number(e.target.value) })}>
              {Array.from({ length: l.quantity + 1 }, (_, n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        ))}
      </fieldset>
      <label className="block">Lý do
        <select required value={reason} onChange={(e) => setReason(e.target.value)} className={field}>
          <option value="" disabled>Chọn lý do</option>
          {Object.entries(RETURN_REASON).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <label className="block">Cách xử lý
        <select value={kind} onChange={(e) => setKind(e.target.value)} className={field}>
          <option value="RETURN">Gửi hàng lại và nhận tiền</option>
          <option value="REFUND_ONLY">Chỉ hoàn tiền, không gửi hàng lại</option>
        </select>
      </label>
      <label className="block">Mô tả thêm (không bắt buộc)
        <textarea rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} className={field} />
      </label>
      <div className="flex gap-2">
        <button disabled={busy || !items.length || !reason} className={buttonClass.primary}>{busy ? "Đang gửi…" : "Gửi yêu cầu"}</button>
        <button type="button" className={buttonClass.secondary} onClick={onDone}>Thôi</button>
      </div>
      <p role="alert" className="text-danger">{error}</p>
    </form>
  );
}

export function Returns({ order, items }: { order: OrderDetail; items: ReturnRequest[] }) {
  const [open, setOpen] = useState(false);
  if (!items.length && !order.returnable.length) return null;
  return (
    <section id="returns" aria-labelledby="returns-title" className="mt-8 text-sm">
      <h2 id="returns-title" className="text-lg font-semibold">Trả hàng</h2>
      {items.length ? <ul className="mt-2 divide-y divide-border rounded-ui border border-border px-4">{items.map((i) => <ReturnCard key={i.id} item={i} />)}</ul> : null}
      {open ? <ReturnForm order={order} onDone={() => setOpen(false)} /> : order.returnable.length ? (
        <div className="mt-3">
          <button type="button" className={buttonClass.secondary} onClick={() => setOpen(true)}>Trả hàng / Hoàn tiền</button>
          {order.return_until ? <p className="mt-2 text-muted">Nhận yêu cầu tới {formatTime(order.return_until)}. Mỗi yêu cầu gồm hàng của một shop.</p> : null}
        </div>
      ) : null}
    </section>
  );
}
