"use client";

import { useRef, useState, type FormEvent } from "react";

import { buttonClass } from "./button";
import { parseSseChunk } from "./sse";

type Message = { role: "user" | "assistant"; text: string; tool?: string; error?: boolean };

export interface AgentPanelProps {
  /** Route handler cùng origin (BFF) — trình duyệt không gọi thẳng agent */
  endpoint?: string;
  title?: string;
}

/** Khung chat với agent (lát 0: chỉ hiển thị text stream). */
export function AgentPanel({ endpoint = "/api/agent/chat", title = "Trợ lý mua sắm" }: AgentPanelProps) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  function patchLast(update: (m: Message) => Message) {
    setMessages((prev) => [...prev.slice(0, -1), update(prev[prev.length - 1]!)]);
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setBusy(true);
    setMessages((prev) => [...prev, { role: "user", text }, { role: "assistant", text: "" }]);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
        signal: controller.signal,
      });
      if (res.status === 401) {
        patchLast((m) => ({ ...m, text: "Bạn cần đăng nhập để trò chuyện với trợ lý.", error: true }));
        return;
      }
      if (!res.ok || !res.body) {
        patchLast((m) => ({ ...m, text: "Trợ lý đang bận, bạn thử lại sau nhé.", error: true }));
        return;
      }
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        const parsed = parseSseChunk(buffer + value);
        buffer = parsed.rest;
        for (const ev of parsed.events) {
          if (ev.type === "token") patchLast((m) => ({ ...m, text: m.text + ev.content, tool: undefined }));
          else if (ev.type === "tool_start") patchLast((m) => ({ ...m, tool: ev.tools.join(", ") }));
          else if (ev.type === "blocked") patchLast((m) => ({ ...m, text: ev.message, error: true }));
          else if (ev.type === "error")
            patchLast((m) => ({ ...m, text: ev.message ?? "Có lỗi xảy ra.", error: true }));
          else if (ev.type === "done") patchLast((m) => ({ ...m, tool: undefined }));
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        patchLast((m) => ({ ...m, text: m.text || "Mất kết nối với trợ lý.", error: true }));
      }
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  return (
    <section aria-label={title} className="flex h-[28rem] flex-col rounded-ui border border-border bg-bg">
      <h2 className="border-b border-border px-4 py-2 text-sm font-semibold">{title}</h2>
      <ol aria-live="polite" className="flex-1 space-y-3 overflow-y-auto px-4 py-3 text-sm">
        {messages.length === 0 ? <li className="text-muted">Hỏi trợ lý về sản phẩm, đơn hàng…</li> : null}
        {messages.map((m, i) => (
          <li key={i} className={m.role === "user" ? "text-right" : ""}>
            <span
              className={`inline-block max-w-[85%] whitespace-pre-wrap rounded-ui px-3 py-2 ${
                m.role === "user" ? "bg-accent text-accent-fg" : m.error ? "bg-surface text-danger" : "bg-surface"
              }`}
            >
              {m.text || (busy && i === messages.length - 1 ? "…" : "")}
            </span>
            {m.tool ? <span className="mt-1 block text-xs text-muted">Đang chạy: {m.tool}</span> : null}
          </li>
        ))}
      </ol>
      <form onSubmit={send} className="flex gap-2 border-t border-border p-3">
        <label htmlFor="agent-input" className="sr-only">
          Tin nhắn cho trợ lý
        </label>
        <input
          id="agent-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Nhập câu hỏi…"
          className="flex-1 rounded-ui border border-border bg-surface px-3 py-1.5 text-sm"
          maxLength={2000}
        />
        {busy ? (
          <button type="button" className={buttonClass.secondary} onClick={() => abortRef.current?.abort()}>
            Dừng
          </button>
        ) : (
          <button type="submit" className={buttonClass.primary} disabled={!input.trim()}>
            Gửi
          </button>
        )}
      </form>
    </section>
  );
}
