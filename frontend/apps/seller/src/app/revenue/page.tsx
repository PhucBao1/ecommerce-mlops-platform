import type { Metadata } from "next";
import Link from "next/link";

import { formatCents, formatTime, shortOrderId } from "@ecom/ui";

import { cellClass, Empty, Page, Pager, Stat, Table } from "@/components/parts";
import { PayoutForm } from "@/components/payout-form";
import { api, need } from "@/lib/api";

export const metadata: Metadata = { title: "Doanh thu · Ecom Seller" };

export default async function RevenuePage({ searchParams }: { searchParams: Promise<{ page_token?: string }> }) {
  const { page_token } = await searchParams;
  const { payments } = await api();
  const [balance, settlements, payouts] = await Promise.all([
    payments.GET("/v1/seller/balance").then(need),
    payments.GET("/v1/seller/settlements", { params: { query: { page_token } } }).then(need),
    payments.GET("/v1/seller/payouts").then(need),
  ]);
  return (
    <Page title="Doanh thu">
      <p className="mt-1 text-sm text-muted">Tiền mô phỏng, không nối ngân hàng.</p>
      <dl className="mt-5 grid gap-3 sm:grid-cols-3">
        <Stat label="Đang giữ" value={formatCents(balance.held_cents)} note="Chờ đơn hoàn thành, chưa trừ phí sàn" />
        <Stat label="Có thể rút" value={formatCents(balance.available_cents)}
          note={balance.available_cents < 0 ? "Âm vì đã hoàn tiền cho khách; bù dần từ đơn sau" : "Đã trừ phí sàn"} />
        <Stat label="Đã rút" value={formatCents(balance.paid_out_cents)} />
      </dl>
      <PayoutForm key={balance.available_cents} availableCents={balance.available_cents} />
      <section aria-labelledby="by-order" className="mt-8">
        <h2 id="by-order" className="text-lg font-semibold">Theo đơn</h2>
        {settlements.items.length === 0 ? <Empty>Chưa có đơn nào.</Empty> : (
          <Table label="Tiền theo đơn" columns={["Đơn", "Trạng thái", { right: "Tiền hàng" }, { right: "Đã hoàn" }, { right: "Phí sàn" }, { right: "Shop nhận" }]}>
            {settlements.items.map((s) => (
              <tr key={s.order_id}>
                <td className={`${cellClass} whitespace-nowrap`}><Link href={`/orders/${s.order_id}`} className="font-medium hover:underline">#{shortOrderId(s.order_id)}</Link></td>
                <td className={cellClass}>{s.released_at ? `Đã nhả ${formatTime(s.released_at)}` : "Đang giữ"}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{formatCents(s.gross_cents)}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{s.refunded_cents ? formatCents(-s.refunded_cents) : "—"}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{s.released_at ? formatCents(-s.fee_cents) : "—"}</td>
                <td className={`${cellClass} text-right font-medium tabular-nums`}>{s.released_at ? formatCents(s.net_cents) : "—"}</td>
              </tr>
            ))}
          </Table>
        )}
        <Pager path="/revenue" current={page_token} next={settlements.next_page_token} />
      </section>
      {payouts.items.length ? (
        <section aria-labelledby="payouts" className="mt-8">
          <h2 id="payouts" className="text-lg font-semibold">Các lần rút tiền</h2>
          <Table label="Các lần rút tiền" columns={["Lúc", "Kết quả", { right: "Số tiền" }]}>
            {payouts.items.map((p) => (
              <tr key={p.id}>
                <td className={cellClass}>{formatTime(p.created_at)}</td>
                <td className={`${cellClass} ${p.status === "FAILED" ? "text-danger" : ""}`}>{p.status === "FAILED" ? "Không thành công, số dư giữ nguyên" : "Đã trả"}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{formatCents(p.amount_cents)}</td>
              </tr>
            ))}
          </Table>
        </section>
      ) : null}
    </Page>
  );
}
