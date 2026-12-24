import { randomUUID } from "node:crypto";

import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { TrackOnMount } from "@ecom/tracking/react";

import { CheckoutForm } from "@/components/checkout-form";
import { lineIssue } from "@/lib/orders";
import { getMyAddresses, getMyProfile } from "@/lib/profile";
import { getCart } from "@/lib/shop";

export const metadata: Metadata = { title: "Thanh toán · Ecom Shop" };

/** Cần đăng nhập (proxy.ts chuyển sang /login rồi quay lại đây — US-1.7 AC4). */
export default async function CheckoutPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const [cart, profile, addresses, { mandate }] = await Promise.all([
    getCart(), getMyProfile().catch(() => null), getMyAddresses().catch(() => []), searchParams]);
  const saved = addresses.find((a) => a.is_default);
  if (cart.items.length === 0 || cart.items.some(lineIssue)) redirect("/cart");
  return (
    <main className="mx-auto max-w-5xl px-4 py-6">
      <TrackOnMount event="track.checkout.started.v1" properties={{ cart_value_cents: cart.total_cents, item_count: cart.item_count }} />
      <h1 className="text-2xl font-semibold">Thanh toán</h1>
      <CheckoutForm
        cart={cart}
        checkoutKey={randomUUID()}
        mandateId={typeof mandate === "string" && /^mnd_[0-9a-f]{32}$/.test(mandate) ? mandate : undefined}
        defaults={{
          full_name: saved?.full_name ?? profile?.display_name ?? profile?.name ?? "",
          phone: saved?.phone ?? profile?.phone ?? "",
          line: saved?.line ?? "",
          province: saved?.province ?? "",
        }}
      />
    </main>
  );
}
