import type { Metadata } from "next";
import Link from "next/link";

import { buttonClass, formatCents } from "@ecom/ui";

import { CartLines } from "@/components/cart-lines";
import { Recommendations } from "@/components/recommendations";
import { lineIssue } from "@/lib/orders";
import { getCart } from "@/lib/shop";

export const metadata: Metadata = { title: "Giỏ hàng · Ecom Shop" };

export default async function CartPage() {
  const cart = await getCart();
  if (cart.items.length === 0) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 text-center">
        <h1 className="text-2xl font-semibold">Giỏ hàng đang trống</h1>
        <Link href="/" className={`mt-6 ${buttonClass.primary}`}>Xem sản phẩm</Link>
      </main>
    );
  }
  const blocked = cart.items.some(lineIssue);
  return (
    <main className="mx-auto grid max-w-5xl gap-8 px-4 py-6 md:grid-cols-[1fr_18rem]">
      <section>
        <h1 className="text-2xl font-semibold">Giỏ hàng</h1>
        <CartLines lines={cart.items} />
      </section>
      <aside className="self-start rounded-ui bg-surface p-5">
        <p className="flex justify-between text-lg font-semibold"><span>Tổng cộng</span><span>{formatCents(cart.total_cents)}</span></p>
        <p className="mt-1 text-sm text-muted">Miễn phí vận chuyển</p>
        {blocked ? (
          <p className="mt-4 text-sm text-danger">Có sản phẩm chưa đặt được, bạn xem lại các dòng có ghi chú.</p>
        ) : (
          <Link href="/checkout" prefetch={false} className={`mt-4 w-full ${buttonClass.primary} py-2.5`}>Thanh toán</Link>
        )}
      </aside>
      <div className="md:col-span-2">
        <Recommendations title="Hay được mua cùng"
          input={{ slot: "cart.complements", cart_product_ids: [...new Set(cart.items.flatMap((i) => i.product_id ?? []))], top_k: 5 }} />
      </div>
    </main>
  );
}
