"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { buttonClass } from "@ecom/ui";

import { problemText, send } from "@/lib/post";

/** Kết quả thanh toán tới qua event nên chậm vài giây: tải lại trạng thái, dừng sau 1 phút. */
export function AutoRefresh() {
  const router = useRouter();
  useEffect(() => {
    let left = 30;
    const timer = setInterval(() => {
      if (left-- <= 0) clearInterval(timer);
      else router.refresh();
    }, 2000);
    return () => clearInterval(timer);
  }, [router]);
  return null;
}

type Props = { orderId: string; cancellable: boolean; paid: boolean; retry: boolean };

export function OrderActions({ orderId, cancellable, paid, retry }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancelKey = useRef<string>(undefined);

  async function run(url: string, headers: Record<string, string>, done: () => void) {
    setBusy(true);
    setError(null);
    const result = await send("POST", url, { order_id: orderId }, headers);
    setBusy(false);
    if (result.ok) done();
    else setError(problemText(result.problem));
  }

  if (!cancellable && !retry) return null;
  return (
    <div className="mt-4">
      {retry ? (
        <button type="button" disabled={busy} className={buttonClass.primary}
          onClick={() => run("/api/orders/restore", {}, () => { router.push("/checkout"); router.refresh(); })}>
          Thanh toán lại
        </button>
      ) : asking ? (
        <div role="group" aria-label="Xác nhận hủy đơn" className="flex flex-wrap items-center gap-3 text-sm">
          <span>{paid ? "Hủy đơn này và hoàn lại tiền?" : "Hủy đơn này?"}</span>
          <button type="button" disabled={busy} className={buttonClass.primary}
            onClick={() => {
              cancelKey.current ??= crypto.randomUUID();
              void run("/api/orders/cancel", { "Idempotency-Key": cancelKey.current }, () => { setAsking(false); router.refresh(); });
            }}>
            {busy ? "Đang hủy…" : "Hủy đơn"}
          </button>
          <button type="button" disabled={busy} className={buttonClass.secondary} onClick={() => setAsking(false)}>Giữ đơn</button>
        </div>
      ) : (
        <button type="button" className={buttonClass.secondary} onClick={() => setAsking(true)}>Hủy đơn</button>
      )}
      <p role="alert" className="mt-2 text-sm text-danger">{error}</p>
    </div>
  );
}
