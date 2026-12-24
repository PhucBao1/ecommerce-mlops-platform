"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import type { StockLevel } from "@ecom/api-client";
import { getTracker, type ViewSource } from "@ecom/tracking";
import { buttonClass } from "@ecom/ui";

import { problemText, send } from "@/lib/post";

const STOCK_TEXT = {
  IN_STOCK: { text: "Còn hàng", tone: "text-success" },
  LOW_STOCK: { text: "Sắp hết hàng", tone: "text-warning" },
  OUT_OF_STOCK: { text: "Hết hàng", tone: "text-danger" },
} as const;

export function AddToCart({ variantId, stock, source }: { variantId: string; stock: StockLevel | null; source: ViewSource }) {
  const router = useRouter();
  const [quantity, setQuantity] = useState(1);
  const [state, setState] = useState<"idle" | "saving" | "added">("idle");
  const [error, setError] = useState<string | null>(null);

  if (!stock) return <p className="mt-4 text-sm text-muted">Chưa kiểm tra được tồn kho, bạn tải lại trang sau ít phút.</p>;
  const label = STOCK_TEXT[stock.availability];

  async function add() {
    setState("saving");
    setError(null);
    const result = await send("POST", "/api/cart/items", { variant_id: variantId, quantity });
    if (!result.ok) {
      setState("idle");
      setError(problemText(result.problem));
      return;
    }
    setState("added");
    getTracker().track("track.cart_item.added.v1", { variant_id: variantId, quantity, source });
    router.refresh(); // số trên biểu tượng giỏ
  }

  return (
    <div className="mt-5">
      <p className={`text-sm font-medium ${label.tone}`}>
        {label.text}
        {stock.availability === "LOW_STOCK" ? `, còn ${stock.available} cái` : ""}
      </p>
      {stock.available > 0 ? (
        <div className="mt-3 flex items-center gap-3">
          <label htmlFor="quantity" className="text-sm">Số lượng</label>
          <select id="quantity" value={quantity} onChange={(e) => setQuantity(Number(e.target.value))}
            className="rounded-ui border border-border bg-surface px-2 py-2 text-sm">
            {Array.from({ length: stock.available }, (_, i) => <option key={i + 1}>{i + 1}</option>)}
          </select>
          <button type="button" onClick={add} disabled={state === "saving"} className={`${buttonClass.primary} px-6 py-2`}>
            {state === "saving" ? "Đang thêm…" : "Thêm vào giỏ"}
          </button>
        </div>
      ) : (
        <button type="button" disabled className={`mt-3 ${buttonClass.primary} px-6 py-2`}>Hết hàng</button>
      )}
      <p role="status" className="mt-2 min-h-5 text-sm">
        {state === "added" ? (
          <>Đã thêm vào giỏ. <Link href="/cart" className="font-medium text-accent hover:underline">Xem giỏ hàng</Link></>
        ) : null}
        {error ? <span className="text-danger">{error}</span> : null}
      </p>
    </div>
  );
}
