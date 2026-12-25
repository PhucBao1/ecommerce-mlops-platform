import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { formatCents, formatTime, shortOrderId } from "@ecom/ui";

import { ActionButton } from "@/components/action-button";
import { Page } from "@/components/parts";
import { api, need } from "@/lib/api";
import { ORDER_STATUS } from "@/lib/labels";

export const metadata: Metadata = { title: "Đơn hàng · Ecom Seller" };

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = await (await api()).orders.GET("/v1/seller/orders/{order_id}", { params: { path: { order_id: id } } });
  if (found.response.status === 404) notFound();
  const order = need(found);
  return (
    <Page title={`Đơn #${shortOrderId(order.id)}`}
      actions={order.can_ship ? <ActionButton url={`/api/orders/orders/${order.id}:ship`} label="Đã gửi" kind="primary" /> : null}>
      <p className="mt-1 text-sm text-muted">
        {ORDER_STATUS[order.status]}, đặt lúc {formatTime(order.created_at)}
        {order.shipped_at ? `, bạn gửi lúc ${formatTime(order.shipped_at)}` : ""}
      </p>
      {order.other_shops ? <p className="mt-2 text-sm">Đơn này còn hàng của shop khác. Đơn chuyển sang “Đang giao” khi mọi shop đã gửi.</p> : null}
      <div className="mt-6 grid gap-8 text-sm md:grid-cols-[2fr_1fr]">
        <section aria-labelledby="items">
          <h2 id="items" className="text-lg font-semibold">Sản phẩm cần gửi</h2>
          <ul className="mt-2 divide-y divide-border rounded-ui border border-border px-4">
            {order.items.map((i) => (
              <li key={i.variant_id} className="flex justify-between gap-4 py-3">
                <Link href={`/products/${i.product_id}`} lang="en" className="line-clamp-2 hover:underline">{i.quantity} × {i.title}</Link>
                <span className="shrink-0 tabular-nums">{formatCents(i.quantity * i.unit_price_cents)}</span>
              </li>
            ))}
            <li className="flex justify-between py-3 font-semibold"><span>Tiền hàng của shop</span><span>{formatCents(order.amount_cents)}</span></li>
          </ul>
        </section>
        {order.shipping ? (
          <section aria-labelledby="to">
            <h2 id="to" className="text-lg font-semibold">Giao tới</h2>
            <address className="mt-2 not-italic leading-relaxed">{order.shipping.full_name}<br />{order.shipping.line}<br />{order.shipping.province}</address>
            <p className="mt-2 text-muted">{order.payment_method === "cod" ? "Thu tiền khi giao" : "Khách đã trả tiền online"}</p>
          </section>
        ) : null}
      </div>
    </Page>
  );
}
