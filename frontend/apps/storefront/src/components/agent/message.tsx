"use client";

import { getToolName, isToolUIPart } from "ai";
import Link from "next/link";
import { useState } from "react";

import { formatCents, RichText } from "@ecom/ui";

import { send } from "@/lib/post";

import { ActionCard } from "./action-card";
import type { AgentMessage, AgentProduct, Decision } from "./types";

const RUNNING: Record<string, string> = {
  search_products: "Đang tìm sản phẩm…",
  get_product: "Đang xem chi tiết sản phẩm…",
  get_reviews: "Đang đọc đánh giá…",
  get_recommendations: "Đang tìm gợi ý…",
  search_policies: "Đang tra chính sách…",
  view_cart: "Đang xem giỏ hàng…",
  list_orders: "Đang xem đơn hàng…",
  get_order: "Đang xem đơn hàng…",
};

function Products({ items }: { items: AgentProduct[] }) {
  return (
    <ul aria-label="Sản phẩm được nhắc tới" className="space-y-2">
      {items.map((p) => (
        <li key={p.id}>
          <Link href={`/p/${p.id}?source=agent`} className="flex gap-3 rounded-ui border border-border p-2 hover:border-accent">
            <span className="block size-14 shrink-0 rounded-ui bg-white p-1">
              {/* eslint-disable-next-line @next/next/no-img-element -- ảnh nhỏ từ CDN, không qua bộ tối ưu */}
              {p.thumbnail_url ? <img src={p.thumbnail_url} alt="" loading="lazy" className="size-full object-contain" /> : null}
            </span>
            <span className="min-w-0">
              <span lang="en" className="line-clamp-2 leading-snug">{p.title}</span>
              <span className="font-semibold">{formatCents(p.price_cents)}</span>
              {p.rating_count > 0 ? <span className="ml-2 text-xs text-muted">{p.rating_avg.toFixed(1)}/5 ({p.rating_count.toLocaleString("vi-VN")})</span> : null}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Feedback({ messageId }: { messageId: string }) {
  const [sent, setSent] = useState(false);
  if (sent) return <p role="status" className="text-xs text-muted">Cảm ơn bạn đã góp ý.</p>;
  const rate = async (helpful: boolean) => {
    if ((await send("POST", "/api/agent/feedback", { message_id: messageId, helpful })).ok) setSent(true);
  };
  return (
    <p className="flex gap-3 text-xs text-muted">
      <button type="button" onClick={() => rate(true)} className="hover:text-fg hover:underline">Hữu ích</button>
      <button type="button" onClick={() => rate(false)} className="hover:text-fg hover:underline">Chưa đúng</button>
    </p>
  );
}

interface Props {
  message: AgentMessage;
  last: boolean;
  busy: boolean;
  onDecide: (decision: Decision) => void;
}

export function Message({ message, last, busy, onDecide }: Props) {
  if (message.role === "user") {
    return (
      <p className="ml-10 self-end whitespace-pre-wrap rounded-ui bg-surface px-3 py-2">
        <span className="sr-only">Bạn: </span>
        {message.parts.map((p) => (p.type === "text" ? p.text : "")).join("")}
      </p>
    );
  }
  const sources = [...new Set(message.parts.flatMap((p) => (p.type === "source-document" ? [p.title] : [])))];
  const hasText = message.parts.some((p) => p.type === "text" && p.text);
  return (
    <div className="space-y-3">
      <span className="sr-only">Trợ lý: </span>
      {message.parts.map((part, i) => {
        if (part.type === "text") return <RichText key={i} text={part.text} Link={Link} />;
        if (part.type === "data-products") return <Products key={i} items={part.data} />;
        if (part.type === "data-action") {
          const action = part.data;
          return (
            <ActionCard key={i} action={action} stale={!last} busy={busy}
              onDecide={(approved) => onDecide({ action_id: action.id, approved, mandate_id: action.mandate_id })} />
          );
        }
        if (busy && last && isToolUIPart(part) && part.state === "input-available") {
          return <p key={i} className="text-muted">{RUNNING[getToolName(part)] ?? "Đang xử lý…"}</p>;
        }
        return null;
      })}
      {sources.length > 0 ? <p className="text-xs text-muted">Nguồn: {sources.join("; ")}</p> : null}
      {hasText && !(busy && last) ? <Feedback messageId={message.id} /> : null}
    </div>
  );
}
