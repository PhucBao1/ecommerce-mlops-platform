"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import type { NotificationItem } from "@ecom/api-client";
import { buttonClass } from "@ecom/ui";

import { OrderActions } from "@/components/order-actions";
import { formatTime } from "@/lib/orders";
import { send } from "@/lib/post";

const RETRY_MS = 30_000;
const SETTLED = ["ORDER_CANCELLED", "ORDER_SHIPPED", "ORDER_DELIVERED", "RETURN_APPROVED", "RETURN_REJECTED", "RETURN_REFUNDED"]; // không còn hủy được

/** Số chưa đọc qua SSE. Tab ẩn thì ngắt: mỗi kết nối chiếm một trong 6 kết nối HTTP/1.1 của trình duyệt. */
function useUnread(): { unread: number; latest: string | null } {
  const [state, setState] = useState<{ unread: number; latest: string | null }>({ unread: 0, latest: null });
  useEffect(() => {
    let source: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    function stop() {
      clearTimeout(retry);
      source?.close();
      source = null;
    }
    function start() {
      stop();
      if (document.hidden) return;
      source = new EventSource("/api/notifications/stream");
      source.addEventListener("unread", (e) => {
        const data = JSON.parse((e as MessageEvent<string>).data) as { unread: number; latest_id: string | null };
        setState({ unread: data.unread, latest: data.latest_id });
      });
      source.onerror = () => {
        // Rớt mạng thì trình duyệt tự nối lại; phản hồi lỗi (401, 502) thì nó bỏ hẳn
        if (source?.readyState === EventSource.CLOSED) retry = setTimeout(start, RETRY_MS);
      };
    }
    start();
    document.addEventListener("visibilitychange", start);
    return () => {
      document.removeEventListener("visibilitychange", start);
      stop();
    };
  }, []);
  return state;
}

export function NotificationBell() {
  const { unread, latest } = useUnread();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [readUpTo, setReadUpTo] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const count = latest !== null && latest === readUpTo ? 0 : unread;

  const load = useCallback(() => send<{ items: NotificationItem[] }>("GET", "/api/notifications").then((result) => {
    setFailed(!result.ok);
    if (!result.ok) return;
    setItems(result.data.items);
    setReadUpTo(result.data.items[0]?.id ?? null);
    void send("POST", "/api/notifications");
  }), []);

  useEffect(() => {
    if (open) void load();
  }, [open, latest, load]);
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    // Nghe ở document: hủy đơn xong thì nút đang có focus biến mất, sự kiện phím không còn đi qua khung này
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  const settled = new Set(items?.filter((n) => SETTLED.includes(n.type)).map((n) => n.order_id));
  return (
    <div ref={root} className="sm:relative">
      <button ref={button} type="button" aria-expanded={open} aria-label={`Thông báo, ${count} chưa đọc`} onClick={() => setOpen(!open)} className={buttonClass.ghost}>
        <svg aria-hidden viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d="M6 9a6 6 0 1 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 0 0 4 0" />
        </svg>
        {count > 0 ? <span className="ml-1 rounded-full bg-accent px-1.5 text-xs font-semibold leading-5 text-accent-fg">{count > 99 ? "99+" : count}</span> : null}
      </button>
      <span role="status" className="sr-only">{count > 0 ? `${count} thông báo chưa đọc` : ""}</span>
      {open ? (
        <section aria-label="Thông báo" className="absolute inset-x-2 z-50 mt-2 max-h-[70dvh] overflow-y-auto rounded-ui border border-border bg-bg shadow-xl sm:inset-x-auto sm:right-0 sm:w-96">
          <h2 className="border-b border-border px-4 py-2 font-semibold">Thông báo</h2>
          {failed ? <p role="alert" className="p-4 text-sm text-danger">Không tải được thông báo, bạn thử lại sau.</p> : null}
          {items?.length === 0 ? <p className="p-4 text-sm text-muted">Chưa có thông báo nào.</p> : null}
          <ul className="divide-y divide-border text-sm">
            {items?.map((n) => (
              <li key={n.id} className={`px-4 py-3 ${n.read_at ? "" : "bg-surface"}`}>
                <Link href={n.link} onClick={() => setOpen(false)} className="font-medium hover:underline">{n.title}</Link>
                <p>{n.body}</p>
                <time dateTime={n.created_at} className="text-xs text-muted">{formatTime(n.created_at)}</time>
                {n.type === "AGENT_ORDER_PLACED" && n.order_id && !settled.has(n.order_id) ? (
                  <OrderActions orderId={n.order_id} cancellable paid={false} retry={false} />
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
