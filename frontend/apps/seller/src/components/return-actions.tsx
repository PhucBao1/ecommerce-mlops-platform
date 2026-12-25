"use client";

import { useState } from "react";

import type { ReturnRequest } from "@ecom/api-client";
import { buttonClass } from "@ecom/ui";

import { useSend } from "@/lib/use-send";

import { inputClass } from "./parts";

export function ReturnActions({ id, status, refundOnly }: { id: string; status: ReturnRequest["status"]; refundOnly: boolean }) {
  const { busy, error, run } = useSend();
  const [refusing, setRefusing] = useState(false);
  const [note, setNote] = useState("");
  const act = (action: string, body: unknown = {}) => run("POST", `/api/orders/returns/${id}:${action}`, body);
  const refuse = status === "REQUESTED" ? (["reject", "Từ chối"] as const) : (["dispute", "Hàng không đúng"] as const);
  if (!["REQUESTED", "APPROVED", "SENT"].includes(status)) return null;
  if (refusing) {
    return (
      <form className="mt-3 max-w-lg" onSubmit={async (e) => { e.preventDefault(); if (await act(refuse[0], { note })) setRefusing(false); }}>
        <label htmlFor={`note-${id}`}>Lý do, khách sẽ thấy</label>
        <textarea id={`note-${id}`} required minLength={5} maxLength={1000} rows={2} value={note} onChange={(e) => setNote(e.target.value)} className={`${inputClass} mt-1`} />
        <div className="mt-2 flex gap-2">
          <button disabled={busy || note.trim().length < 5} className={buttonClass.primary}>{status === "REQUESTED" ? "Từ chối yêu cầu" : "Chuyển sàn xem xét"}</button>
          <button type="button" className={buttonClass.secondary} onClick={() => setRefusing(false)}>Thôi</button>
        </div>
        {error ? <p role="alert" className="mt-2 text-danger">{error}</p> : null}
      </form>
    );
  }
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      {status === "REQUESTED" ? (
        <button type="button" disabled={busy} className={buttonClass.primary} onClick={() => act("approve")}>{refundOnly ? "Đồng ý hoàn tiền" : "Đồng ý trả hàng"}</button>
      ) : (
        <>
          <button type="button" disabled={busy} className={buttonClass.primary} onClick={() => act("receive", { condition: "resellable" })}>Đã nhận, còn bán được</button>
          <button type="button" disabled={busy} className={buttonClass.secondary} onClick={() => act("receive", { condition: "damaged" })}>Đã nhận, hàng hỏng</button>
        </>
      )}
      {status !== "APPROVED" ? <button type="button" disabled={busy} className={buttonClass.ghost} onClick={() => setRefusing(true)}>{refuse[1]}</button> : null}
      {error ? <p role="alert" className="basis-full text-danger">{error}</p> : null}
    </div>
  );
}
