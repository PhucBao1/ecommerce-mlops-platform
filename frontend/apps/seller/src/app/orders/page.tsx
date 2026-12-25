import type { Metadata } from "next";
import Link from "next/link";

import { formatCents, formatTime, shortOrderId } from "@ecom/ui";

import { ActionButton } from "@/components/action-button";
import { cellClass, Empty, Page, Pager, Table } from "@/components/parts";
import { api, need } from "@/lib/api";
import { ORDER_STATUS } from "@/lib/labels";

export const metadata: Metadata = { title: "Đơn hàng · Ecom Seller" };

export default async function OrdersPage({ searchParams }: { searchParams: Promise<{ to_ship?: string; page_token?: string }> }) {
  const { to_ship, page_token } = await searchParams;
  const waiting = to_ship === "1";
  const list = need(await (await api()).orders.GET("/v1/seller/orders", { params: { query: { to_ship: waiting, page_token } } }));
  const tab = (href: string, label: string, current: boolean) => (
    <Link href={href} aria-current={current ? "page" : undefined}
      className={`rounded-ui border px-3 py-1.5 text-sm ${current ? "border-accent font-medium" : "border-border text-muted"}`}>{label}</Link>
  );
  return (
    <Page title="Đơn hàng">
      <div className="mt-4 flex gap-2">{tab("/orders", "Tất cả", !waiting)}{tab("/orders?to_ship=1", "Chờ gửi", waiting)}</div>
      {list.items.length === 0 ? <Empty>{waiting ? "Không có đơn nào chờ gửi." : "Shop chưa có đơn nào."}</Empty> : (
        <Table label="Đơn hàng" columns={["Đơn", "Sản phẩm của shop", { right: "Tiền hàng" }, "Trạng thái", ""]}>
          {list.items.map((o) => (
            <tr key={o.id}>
              <td className={`${cellClass} whitespace-nowrap`}>
                <Link href={`/orders/${o.id}`} className="font-medium hover:underline">#{shortOrderId(o.id)}</Link>
                <span className="block text-muted">{formatTime(o.created_at)}</span>
              </td>
              <td className={cellClass}><span lang="en" className="line-clamp-2">{o.items.map((i) => `${i.quantity} × ${i.title}`).join(" · ")}</span></td>
              <td className={`${cellClass} text-right tabular-nums`}>{formatCents(o.amount_cents)}</td>
              <td className={`${cellClass} whitespace-nowrap`}>{o.status === "CONFIRMED" && o.shipped_at ? "Đã gửi, chờ shop khác" : ORDER_STATUS[o.status]}</td>
              <td className={`${cellClass} text-right`}>
                {o.can_ship ? <ActionButton url={`/api/orders/orders/${o.id}:ship`} label="Đã gửi" kind="primary" name={`Đã gửi đơn ${shortOrderId(o.id)}`} /> : null}
              </td>
            </tr>
          ))}
        </Table>
      )}
      <Pager path="/orders" query={{ to_ship }} current={page_token} next={list.next_page_token} />
    </Page>
  );
}
