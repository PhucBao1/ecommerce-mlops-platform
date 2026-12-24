"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { buttonClass } from "@ecom/ui";

import { problemText, send } from "@/lib/post";

const LABEL = ["Rất tệ", "Tệ", "Tạm được", "Tốt", "Rất tốt"];

/** Viết đánh giá cho một sản phẩm trong đơn đã giao (US-1.12). */
export function ReviewForm({ orderId, productId, title }: { orderId: string; productId: string; title: string }) {
  const router = useRouter();
  const id = useId();
  const [open, setOpen] = useState(false);
  const [rating, setRating] = useState(0);
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (rating === 0) return setError("Bạn chọn số sao nhé.");
    if (!content.trim()) return setError("Bạn viết vài chữ về sản phẩm nhé.");
    setBusy(true);
    setError(null);
    const result = await send("POST", "/api/reviews", { order_id: orderId, product_id: productId, rating, content });
    setBusy(false);
    if (result.ok || result.problem.code === "ALREADY_REVIEWED") router.refresh();
    else setError(problemText(result.problem));
  }

  if (!open) {
    return (
      <button type="button" className={`mt-2 ${buttonClass.secondary}`} onClick={() => setOpen(true)}>
        Viết đánh giá<span className="sr-only"> cho {title}</span>
      </button>
    );
  }
  return (
    <form onSubmit={submit} aria-label={`Đánh giá ${title}`} className="mt-3 space-y-3 rounded-ui bg-surface p-4">
      <fieldset>
        <legend className="text-sm font-medium">Bạn chấm mấy sao?</legend>
        <div className="mt-1 flex items-center gap-1">
          {LABEL.map((label, i) => (
            <label key={label} className="cursor-pointer rounded-ui text-2xl leading-none has-focus-visible:outline-2 has-focus-visible:outline-accent">
              <input type="radio" name={`${id}-rating`} value={i + 1} checked={rating === i + 1} onChange={() => setRating(i + 1)} className="sr-only" />
              <span aria-hidden className={i < rating ? "text-warning" : "text-border"}>★</span>
              <span className="sr-only">{i + 1} sao, {label}</span>
            </label>
          ))}
          <span aria-hidden className="ml-2 text-sm text-muted">{LABEL[rating - 1]}</span>
        </div>
      </fieldset>
      <div>
        <label htmlFor={`${id}-content`} className="text-sm font-medium">Nhận xét</label>
        <textarea id={`${id}-content`} rows={4} maxLength={5000} value={content} onChange={(e) => setContent(e.target.value)}
          className="mt-1 w-full rounded-ui border border-border bg-bg px-3 py-2 text-sm" />
        <p className="text-xs text-muted">Hiện công khai dưới tên ẩn danh. Đừng ghi số điện thoại hay địa chỉ.</p>
      </div>
      <p role="alert" className="text-sm text-danger">{error}</p>
      <div className="flex gap-3">
        <button type="submit" disabled={busy} className={buttonClass.primary}>{busy ? "Đang gửi…" : "Gửi đánh giá"}</button>
        <button type="button" disabled={busy} className={buttonClass.ghost} onClick={() => setOpen(false)}>Để sau</button>
      </div>
    </form>
  );
}
