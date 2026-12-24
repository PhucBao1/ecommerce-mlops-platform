import { randomUUID } from "node:crypto";

import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { TrackOnMount } from "@ecom/tracking/react";

import { CheckoutForm } from "@/components/checkout-form";
import { lineIssue } from "@/lib/orders";
import { getMyProfile } from "@/lib/profile";
import { getCart } from "@/lib/shop";

export const metadata: Metadata = { title: "Thanh toán · Ecom Shop" };

/** Cần đăng nhập (proxy.ts chuyển sang /login rồi quay lại đây — US-1.7 AC4). */
export default async function CheckoutPage() {
  const [cart, profile] = await Promise.all([getCart(), getMyProfile().catch(() => null)]);
  if (cart.items.length === 0 || cart.items.some(lineIssue)) redirect("/cart");
  return (
    <main className="mx-auto max-w-5xl px-4 py-6">
      <TrackOnMount event="track.checkout.started.v1" properties={{ cart_value_cents: cart.total_cents, item_count: cart.item_count }} />
      <h1 className="text-2xl font-semibold">Thanh toán</h1>
      <CheckoutForm
        cart={cart}
        checkoutKey={randomUUID()}
        defaults={{ full_name: profile?.display_name ?? profile?.name ?? "", phone: profile?.phone ?? "" }}
      />
    </main>
  );
}
