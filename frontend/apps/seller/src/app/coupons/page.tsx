import type { Metadata } from "next";

import { formatCents, formatTime } from "@ecom/ui";

import { ActionButton } from "@/components/action-button";
import { CouponForm } from "@/components/coupon-form";
import { cellClass, Empty, Page, Table } from "@/components/parts";
import { api, need } from "@/lib/api";
import { COUPON_STATUS } from "@/lib/labels";

export const metadata: Metadata = { title: "Mã giảm giá · Ecom Seller" };

export default async function CouponsPage() {
  const { items } = need(await (await api()).orders.GET("/v1/seller/coupons"));
  return (
    <Page title="Mã giảm giá">
      <p className="mt-1 text-sm text-muted">Mã chỉ giảm hàng của shop bạn, và shop chịu số tiền giảm. Mỗi khách dùng một mã một lần.</p>
      <CouponForm key={items[0]?.id} />
      {items.length === 0 ? <Empty>Chưa có mã nào.</Empty> : (
        <Table label="Mã giảm giá" columns={["Mã", "Giảm", "Hạn dùng", { right: "Đã dùng" }, { right: "Tiền đã giảm" }, "Trạng thái", ""]}>
          {items.map((c) => (
            <tr key={c.id}>
              <td className={`${cellClass} font-medium`}>{c.code}</td>
              <td className={cellClass}>
                {c.kind === "percent" ? `${c.value}%` : formatCents(c.value)}
                {c.max_discount_cents ? `, tối đa ${formatCents(c.max_discount_cents)}` : ""}
                {c.min_order_cents ? <span className="block text-muted">Đơn từ {formatCents(c.min_order_cents)}</span> : null}
              </td>
              <td className={`${cellClass} whitespace-nowrap`}>{formatTime(c.ends_at)}</td>
              <td className={`${cellClass} text-right tabular-nums`}>{c.redeemed_count}/{c.max_redemptions}</td>
              <td className={`${cellClass} text-right tabular-nums`}>{formatCents(c.discount_cents)}</td>
              <td className={`${cellClass} whitespace-nowrap`}>{COUPON_STATUS[c.status]}</td>
              <td className={`${cellClass} text-right`}>
                {c.status !== "ENDED" ? <ActionButton url={`/api/orders/coupons/${c.id}:end`} label="Dừng mã" name={`Dừng mã ${c.code}`} confirm="Khách sẽ không dùng được nữa." /> : null}
              </td>
            </tr>
          ))}
        </Table>
      )}
    </Page>
  );
}
