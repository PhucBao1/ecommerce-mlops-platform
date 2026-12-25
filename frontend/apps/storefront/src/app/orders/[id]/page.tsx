import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { buttonClass, formatCents } from "@ecom/ui";

import { AutoRefresh, OrderActions } from "@/components/order-actions";
import { Returns } from "@/components/returns";
import { ReviewForm } from "@/components/review-form";
import { formatTime, REASON_LABEL, shortId, STATUS_LABEL, statusTone } from "@/lib/orders";
import { getMyReviews } from "@/lib/reviews";
import { getOrder, getReturns } from "@/lib/shop";

export const metadata: Metadata = { title: "Đơn hàng · Ecom Shop" };

const HEADLINE: Partial<Record<string, string>> = {
  CONFIRMED: "Đặt hàng thành công",
  AWAITING_PAYMENT: "Đơn đang chờ thanh toán",
  PENDING: "Đơn đang được xử lý",
  SHIPPED: "Đơn đang trên đường giao",
  DELIVERED: "Đơn đã giao",
  COMPLETED: "Đơn đã hoàn thành",
  CANCELLED: "Đơn đã hủy",
  REJECTED: "Đơn không đặt được",
};
const REFUND: Partial<Record<string, string>> = { PENDING: "Đang hoàn tiền", DONE: "Đã hoàn tiền (giả lập)" };

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const order = await getOrder((await params).id);
  if (!order) notFound();
  const received = order.status === "DELIVERED" || order.status === "COMPLETED";
  const [mine, returns] = received ? await Promise.all([getMyReviews(order.id), getReturns(order.id)]) : [null, []];
  const returning = returns.some((r) => ["REQUESTED", "APPROVED", "SENT", "ESCALATED", "REFUNDING"].includes(r.status));
  const waiting = order.status === "AWAITING_PAYMENT" || order.status === "PENDING";
  const reason = order.cancel_reason ?? order.history.at(-1)?.reason;
  return (
    <main className="mx-auto max-w-3xl px-4 py-6">
      {waiting || order.refund_status === "PENDING" || returns.some((r) => r.status === "REFUNDING") ? <AutoRefresh /> : null}
      <nav className="text-sm text-muted"><Link href="/orders" className="hover:underline">Đơn của tôi</Link></nav>
      <h1 className={`mt-2 text-2xl font-semibold ${statusTone(order.status)}`}>{HEADLINE[order.status]}</h1>
      <p className="mt-1 text-sm text-muted">Đơn #{shortId(order.id)}, đặt lúc {formatTime(order.created_at)}</p>
      {order.placed_by_agent ? <p className="mt-2 text-sm">Trợ lý đặt thay bạn, trong hạn mức bạn đã duyệt.</p> : null}
      {reason && REASON_LABEL[reason] ? <p className="mt-2 text-sm">{REASON_LABEL[reason]}.</p> : null}
      {REFUND[order.refund_status] ? <p className="mt-2 text-sm font-medium">{REFUND[order.refund_status]}.</p> : null}
      {order.status === "AWAITING_PAYMENT" && order.payment_redirect_url ? (
        <div className="mt-4 rounded-ui bg-surface p-4 text-sm">
          <p>
            Nếu bạn vừa trả tiền, trang này sẽ tự cập nhật.
            {order.expires_at ? ` Hàng được giữ tới ${formatTime(order.expires_at)}.` : ""}
          </p>
          <a href={order.payment_redirect_url} className={`mt-3 ${buttonClass.primary}`}>Tiếp tục thanh toán</a>
        </div>
      ) : null}
      <OrderActions
        orderId={order.id}
        cancellable={order.cancellable}
        paid={order.status === "CONFIRMED" && order.payment_method === "simulated"}
        retry={order.status === "CANCELLED"}
        receivable={order.status === "DELIVERED" && !returning}
      />
      <section aria-labelledby="items" className="mt-8">
        <h2 id="items" className="text-lg font-semibold">Sản phẩm</h2>
        <ul className="mt-2 divide-y divide-border rounded-ui border border-border px-4 text-sm">
          {order.items.map((i) => (
            <li key={i.variant_id} className="py-3">
              <div className="flex justify-between gap-4">
                <Link href={`/p/${i.product_id}`} lang="en" className="line-clamp-2 hover:underline">{i.quantity} × {i.title}</Link>
                <span className="shrink-0">{formatCents(i.unit_price_cents * i.quantity)}</span>
              </div>
              {mine?.has(i.product_id) ? (
                <p className="mt-2 text-muted">Bạn đã đánh giá {mine.get(i.product_id)!.rating} sao</p>
              ) : mine ? (
                <ReviewForm orderId={order.id} productId={i.product_id} title={i.title} />
              ) : null}
            </li>
          ))}
          {order.discount_cents ? (
            <li className="flex justify-between py-3"><span>Mã giảm giá</span><span className="text-success">{formatCents(-order.discount_cents)}</span></li>
          ) : null}
          <li className="flex justify-between py-3 text-base font-semibold"><span>Tổng cộng</span><span>{formatCents(order.total_cents)}</span></li>
        </ul>
      </section>
      {received ? <Returns order={order} items={returns} /> : null}
      <div className="mt-8 grid gap-8 text-sm sm:grid-cols-2">
        <section aria-labelledby="shipping">
          <h2 id="shipping" className="text-lg font-semibold">Giao tới</h2>
          {order.shipping ? (
            <address className="mt-2 not-italic leading-relaxed">
              {order.shipping.full_name}<br />{order.shipping.phone}<br />{order.shipping.line}<br />{order.shipping.province}
            </address>
          ) : null}
          <p className="mt-2 text-muted">{order.payment_method === "cod" ? "Thanh toán khi nhận hàng" : "Thanh toán online (thử nghiệm)"}</p>
        </section>
        <section aria-labelledby="history">
          <h2 id="history" className="text-lg font-semibold">Lịch sử</h2>
          <ol className="mt-2 space-y-1">
            {order.history.map((h, i) => (
              <li key={i} className="flex justify-between gap-4"><span>{STATUS_LABEL[h.status]}</span><time dateTime={h.at} className="text-muted">{formatTime(h.at)}</time></li>
            ))}
          </ol>
        </section>
      </div>
    </main>
  );
}
