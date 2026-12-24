"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { buttonClass, formatCents } from "@ecom/ui";

import type { ActionStatus, AgentAction } from "./types";

const TITLES: Record<string, string> = {
  add_to_cart: "Thêm vào giỏ",
  update_cart_item: "Đổi số lượng trong giỏ",
  remove_from_cart: "Bỏ khỏi giỏ",
  cancel_order: "Hủy đơn hàng",
  propose_cart: "Giỏ trợ lý chọn cho bạn",
  checkout: "Đặt đơn thay bạn",
};

const OUTCOMES: Record<Exclude<ActionStatus, "PENDING">, { text: string; tone: string }> = {
  APPROVED: { text: "Đang thực hiện…", tone: "text-muted" },
  EXECUTED: { text: "Đã xong", tone: "text-success" },
  FAILED: { text: "Không làm được", tone: "text-danger" },
  REJECTED: { text: "Bạn đã từ chối", tone: "text-muted" },
  EXPIRED: { text: "Đã hết hạn duyệt", tone: "text-muted" },
  CANCELLED: { text: "Đã hủy vì bạn nhắn tiếp", tone: "text-muted" },
};

/** Quá giờ thì khóa nút; không bao giờ tự duyệt (US-2.3 AC3). */
function useExpired(expiresAt: string, active: boolean): boolean {
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setExpired(true), Math.max(0, Date.parse(expiresAt) - Date.now()));
    return () => clearTimeout(timer);
  }, [expiresAt, active]);
  return expired;
}

interface Props {
  action: AgentAction;
  /** Thẻ ở tin nhắn cũ: khách đã nhắn tiếp nên server đã hủy */
  stale: boolean;
  busy: boolean;
  onDecide: (approved: boolean) => void;
}

export function ActionCard({ action, stale, busy, onDecide }: Props) {
  const waiting = action.status === "PENDING" && !stale;
  const expired = useExpired(action.expires_at, waiting);
  const { items, total_cents: total } = action.preview;
  const orderId = action.order_id ?? action.preview.order_id;
  const isCart = action.tool === "propose_cart";
  const title = TITLES[action.tool] ?? "Việc cần bạn duyệt";
  const status = action.status === "PENDING" ? (stale ? "CANCELLED" : expired ? "EXPIRED" : null) : action.status;
  const outcome = status ? OUTCOMES[status] : null;
  return (
    <section aria-label={title} className={`rounded-ui border p-3 ${waiting && !expired ? "border-accent" : "border-border"}`}>
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-semibold">{title}</h3>
        {outcome ? <span className={`shrink-0 text-xs font-medium ${outcome.tone}`}>{isCart && status === "EXECUTED" ? "Bạn đã duyệt" : outcome.text}</span> : null}
      </div>
      {orderId ? <Link href={`/orders/${orderId}`} className="text-xs text-accent hover:underline">Xem đơn</Link> : null}
      <ul className="mt-2 space-y-1.5">
        {items.map((item, i) => (
          <li key={i} className="flex justify-between gap-3">
            <span lang="en" className="line-clamp-2">
              {item.old_quantity ? `${item.old_quantity} → ${item.quantity}` : item.quantity} × {item.title}
            </span>
            <span className="shrink-0">{formatCents(item.unit_price_cents * item.quantity)}</span>
          </li>
        ))}
      </ul>
      {total !== null && (items.length > 1 || isCart || orderId || action.tool === "checkout") ? (
        <p className="mt-2 flex justify-between border-t border-border pt-2 font-semibold"><span>Tổng cộng</span><span>{formatCents(total)}</span></p>
      ) : null}
      {action.status === "FAILED" ? <p className="mt-2 text-danger">{action.error}</p> : null}
      {waiting && !expired ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button type="button" disabled={busy} onClick={() => onDecide(true)} className={buttonClass.primary}>Duyệt</button>
          <button type="button" disabled={busy} onClick={() => onDecide(false)} className={buttonClass.secondary}>Từ chối</button>
          <span className="text-xs text-muted">
            Hạn duyệt {new Date(action.expires_at).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}
          </span>
        </div>
      ) : null}
      {isCart && action.status === "EXECUTED" ? (
        <Link href={`/checkout?mandate=${action.mandate_id}`} prefetch={false} className={`mt-3 w-full ${buttonClass.primary}`}>Thanh toán giỏ này</Link>
      ) : null}
    </section>
  );
}
