"use client";

import { useState } from "react";

import { buttonClass } from "@ecom/ui";

import { useSend } from "@/lib/use-send";

type Props = { url: string; body?: unknown; label: string; confirm?: string; kind?: "primary" | "secondary"; name?: string };

/** Nút gửi một thao tác. Có `confirm` thì hỏi lại một lần. `name`: nhãn đầy đủ cho trình đọc màn hình. */
export function ActionButton({ url, body, label, confirm, kind = "secondary", name }: Props) {
  const { busy, error, run } = useSend();
  const [asking, setAsking] = useState(false);
  const go = async () => {
    await run("POST", url, body);
    setAsking(false);
  };
  return (
    <span className="inline-flex flex-wrap items-center gap-2 text-sm">
      {asking ? (
        <>
          <span>{confirm}</span>
          <button type="button" disabled={busy} className={buttonClass.primary} onClick={go}>{busy ? "Đang lưu…" : label}</button>
          <button type="button" disabled={busy} className={buttonClass.secondary} onClick={() => setAsking(false)}>Thôi</button>
        </>
      ) : (
        <button type="button" disabled={busy} aria-label={name} className={buttonClass[kind]} onClick={confirm ? () => setAsking(true) : go}>
          {busy ? "Đang lưu…" : label}
        </button>
      )}
      {error ? <span role="alert" className="text-danger">{error}</span> : null}
    </span>
  );
}
