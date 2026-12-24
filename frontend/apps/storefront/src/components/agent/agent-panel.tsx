"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import { SignInButton } from "@ecom/auth/client";
import { buttonClass } from "@ecom/ui";

import { send } from "@/lib/post";

import { ModeSettings } from "./mode-settings";
import { MODES } from "./types";

// AI SDK chỉ tải khi khách mở khung chat
const Chat = dynamic(() => import("./chat").then((m) => m.Chat), { ssr: false });

/** Khung trợ lý, có ở mọi trang. Nằm trong layout nên chuyển trang vẫn giữ cuộc trò chuyện. */
export function AgentPanel({ signedIn }: { signedIn: boolean }) {
  const [open, setOpen] = useState(false);
  const [round, setRound] = useState(0);
  const [mode, setMode] = useState<number | null>(null);
  const [settings, setSettings] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open || !signedIn) return;
    void send<{ mode: number }>("GET", "/api/agent/mode").then((r) => setMode(r.ok ? r.data.mode : null));
  }, [open, signedIn]);

  function close() {
    setOpen(false);
    setSettings(false);
    requestAnimationFrame(() => opener.current?.focus());
  }

  if (!open) {
    return (
      <button ref={opener} type="button" onClick={() => setOpen(true)} className={`fixed bottom-4 right-4 z-40 ${buttonClass.primary} px-4 py-2.5 shadow-lg`}>
        Hỏi trợ lý
      </button>
    );
  }
  return (
    <section aria-label="Trợ lý mua sắm" onKeyDown={(e) => e.key === "Escape" && close()}
      className="fixed inset-0 z-40 flex flex-col bg-bg shadow-xl sm:inset-auto sm:bottom-4 sm:right-4 sm:h-[min(44rem,calc(100dvh-2rem))] sm:w-[26rem] sm:rounded-ui sm:border sm:border-border">
      <header className="flex items-center justify-between gap-2 border-b border-border px-4 py-2">
        <h2 className="font-semibold">Trợ lý</h2>
        <div className="flex items-center">
          {signedIn ? (
            <button type="button" className={buttonClass.ghost} onClick={async () => {
              (await import("./chat")).forgetConversation();
              setRound(round + 1);
            }}>
              Cuộc mới
            </button>
          ) : null}
          <button type="button" className={buttonClass.ghost} onClick={close}>Đóng</button>
        </div>
      </header>
      {signedIn ? (
        <>
          <button type="button" aria-expanded={settings} onClick={() => setSettings(!settings)}
            className="flex justify-between gap-3 border-b border-border px-4 py-2 text-left text-sm hover:bg-surface">
            <span><span className="text-muted">Trợ lý được phép: </span><span className="font-medium">{MODES.find((m) => m.mode === mode)?.name ?? "…"}</span></span>
            <span className="text-accent">{settings ? "Xong" : "Đổi"}</span>
          </button>
          {settings && mode !== null ? <ModeSettings mode={mode} onChange={setMode} /> : null}
          <Chat key={round} />
        </>
      ) : (
        <div className="p-6 text-sm">
          <p>Đăng nhập để trợ lý xem được giỏ, đơn hàng và giữ riêng cuộc trò chuyện của bạn.</p>
          <SignInButton className={`mt-4 ${buttonClass.primary}`} />
        </div>
      )}
    </section>
  );
}
