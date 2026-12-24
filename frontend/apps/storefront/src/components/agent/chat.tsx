"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport } from "ai";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import type { Conversation } from "@ecom/api-client";
import { buttonClass } from "@ecom/ui";

import { send } from "@/lib/post";

import { Message } from "./message";
import type { AgentMessage, Decision } from "./types";

const STORE = "ecom.agent.conversation";
const CONVERSATION_ID = /^cnv_[0-9a-f]{32}$/;
const EXAMPLES = ["Tai nghe chống ồn dưới $80", "Đổi trả trong bao lâu?", "Đơn gần nhất của tôi tới đâu rồi?"];

/** Mở đúng cuộc trò chuyện mà thông báo nhắc tới (US-2.8). Của người khác thì server trả 404. */
export function openConversation(id: string) {
  if (CONVERSATION_ID.test(id)) localStorage.setItem(STORE, id);
}

/** Quên cuộc trò chuyện trên trình duyệt này và xóa ở server. */
export function forgetConversation() {
  const id = localStorage.getItem(STORE);
  localStorage.removeItem(STORE);
  if (id) void fetch(`/api/agent/conversations?id=${id}`, { method: "DELETE" }).catch(() => {});
}

async function conversationId(): Promise<string> {
  const saved = localStorage.getItem(STORE);
  if (saved) return saved;
  const created = await send<{ id: string }>("POST", "/api/agent/conversations");
  if (!created.ok) throw new Error(JSON.stringify(created.problem));
  localStorage.setItem(STORE, created.data.id);
  return created.data.id;
}

const textOf = (m: AgentMessage | undefined) => m?.parts.map((p) => (p.type === "text" ? p.text : "")).join("") ?? "";

/**
 * Chỉ gửi câu mới hoặc mã hành động vừa bấm. Lịch sử nằm ở server; trình duyệt không gửi lại nó, nên không
 * dựng được lời trợ lý hay lần duyệt giả.
 */
const transport = new DefaultChatTransport<AgentMessage>({
  prepareSendMessagesRequest: async ({ messages, body }) =>
    body?.decision
      ? { api: "/api/agent/actions", body: body.decision as Decision }
      : { api: "/api/agent/messages", body: { conversation_id: await conversationId(), text: textOf(messages.at(-1)) } },
});

/** Lỗi HTTP mang nguyên problem+json trong `message`; lỗi giữa stream là câu tiếng Việt của agent. */
function errorText(error: Error): string {
  if (error instanceof TypeError) return "Mất kết nối, bạn kiểm tra mạng rồi thử lại.";
  try {
    const { code, detail } = JSON.parse(error.message) as { code?: string; detail?: string };
    return code === "UNAUTHENTICATED" ? "Phiên đăng nhập đã hết hạn, bạn tải lại trang để đăng nhập." : (detail ?? "Có lỗi xảy ra, bạn thử lại sau.");
  } catch {
    return error.message;
  }
}

export function Chat({ onExecuted }: { onExecuted: () => void }) {
  const router = useRouter();
  const [input, setInput] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const sending = useRef("");
  const bottom = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const setMessagesRef = useRef<(messages: AgentMessage[]) => void>(() => {});

  /** Lấy lại đúng những gì server đã lưu. Trả false nếu không đọc được. */
  const reload = useCallback(async (): Promise<AgentMessage[] | null> => {
    const id = localStorage.getItem(STORE);
    if (!id) return null;
    const result = await send<Conversation>("GET", `/api/agent/conversations?id=${id}`);
    if (!result.ok) {
      // Hết hạn giữ, đã xóa, hoặc của tài khoản khác vừa dùng máy này
      if (result.status === 404) {
        localStorage.removeItem(STORE);
        setMessagesRef.current([]);
      }
      return null;
    }
    const messages = result.data.messages as unknown as AgentMessage[];
    setMessagesRef.current(messages);
    return messages;
  }, []);

  const { messages, setMessages, sendMessage, status } = useChat<AgentMessage>({
    transport,
    onData: (part) => {
      if (part.type !== "data-action" || part.data.status !== "EXECUTED") return;
      router.refresh(); // giỏ, đơn trên trang
      onExecuted();
    },
    onError: async (error) => {
      setProblem(errorText(error));
      const saved = await reload();
      // Câu vừa gửi chưa được lưu thì trả lại ô nhập
      if (sending.current && textOf(saved?.filter((m) => m.role === "user").at(-1)) !== sending.current) setInput(sending.current);
      sending.current = "";
    },
  });
  const busy = status === "submitted" || status === "streaming";

  useEffect(() => {
    setMessagesRef.current = setMessages;
  }, [setMessages]);
  useEffect(() => {
    void reload().finally(() => setLoading(false));
    field.current?.focus();
  }, [reload]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [messages, problem]);

  function ask(text: string) {
    if (!text.trim() || busy || loading) return;
    sending.current = text.trim();
    setProblem(null);
    setInput("");
    void sendMessage({ text: text.trim() });
  }

  function decide(decision: Decision) {
    if (busy) return;
    sending.current = "";
    setProblem(null);
    void sendMessage(undefined, { body: { decision } });
  }

  return (
    <>
      <div role="log" aria-live="polite" aria-busy={busy} className="flex flex-1 flex-col gap-4 overflow-y-auto p-4 text-sm leading-relaxed">
        {messages.length === 0 && !loading ? (
          <div>
            <p>Mình tìm và so sánh sản phẩm, xem giỏ, đơn hàng và chính sách giúp bạn. Không ai trả tiền để mình ưu tiên sản phẩm của họ.</p>
            <ul className="mt-3 space-y-2">
              {EXAMPLES.map((text) => (
                <li key={text}><button type="button" onClick={() => ask(text)} className={buttonClass.secondary}>{text}</button></li>
              ))}
            </ul>
          </div>
        ) : null}
        {messages.map((m, i) => <Message key={m.id} message={m} last={i === messages.length - 1} busy={busy} onDecide={decide} />)}
        {status === "submitted" ? <p className="text-muted">Đang suy nghĩ…</p> : null}
        <p role="alert" className="text-danger">{problem}</p>
        <div ref={bottom} />
      </div>
      <form className="flex items-end gap-2 border-t border-border p-3" onSubmit={(e: FormEvent) => { e.preventDefault(); ask(input); }}>
        <label htmlFor="agent-input" className="sr-only">Nhắn cho trợ lý</label>
        <textarea id="agent-input" ref={field} rows={2} maxLength={2000} value={input} placeholder="Bạn cần tìm gì?"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e: KeyboardEvent) => {
            // isComposing: đang gõ dấu tiếng Việt thì Enter không gửi
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              ask(input);
            }
          }}
          className="flex-1 resize-none rounded-ui border border-border bg-surface px-3 py-2 text-sm" />
        <button type="submit" disabled={busy || loading || !input.trim()} className={`${buttonClass.primary} py-2`}>Gửi</button>
      </form>
    </>
  );
}
