import type { Metadata } from "next";
import Link from "next/link";

import { buttonClass, formatCents } from "@ecom/ui";

import { formatTime, shortId, STATUS_LABEL, statusTone } from "@/lib/orders";
import { getOrders } from "@/lib/shop";

export const metadata: Metadata = { title: "Đơn của tôi · Ecom Shop" };

export default async function OrdersPage({ searchParams }: { searchParams: Promise<{ page_token?: string }> }) {
  const { page_token } = await searchParams;
  const { items, nextPageToken } = await getOrders(page_token);
  return (
    <main className="mx-auto max-w-3xl px-4 py-6">
      <h1 className="text-2xl font-semibold">Đơn của tôi</h1>
      {items.length === 0 ? <p className="mt-6 text-muted">Bạn chưa có đơn nào.</p> : null}
      <ul className="mt-5 space-y-3">
        {items.map((o) => (
          <li key={o.id}>
            <Link href={`/orders/${o.id}`} className="block rounded-ui border border-border p-4 hover:border-accent">
              <span className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-medium">#{shortId(o.id)}</span>
                <span className={`text-sm font-medium ${statusTone(o.status)}`}>{STATUS_LABEL[o.status]}</span>
              </span>
              <span lang="en" className="mt-1 line-clamp-1 text-sm text-muted">{o.items.map((i) => i.title).join(" · ")}</span>
              <span className="mt-2 flex justify-between text-sm">
                <span className="text-muted">{formatTime(o.created_at)}, {o.item_count} sản phẩm</span>
                <span className="font-semibold">{formatCents(o.total_cents)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <div className="mt-6 flex justify-center gap-3">
        {page_token ? <Link href="/orders" className={buttonClass.secondary}>Về trang đầu</Link> : null}
        {nextPageToken ? (
          <Link href={`/orders?page_token=${encodeURIComponent(nextPageToken)}`} className={buttonClass.primary}>Trang tiếp</Link>
        ) : null}
      </div>
    </main>
  );
}
