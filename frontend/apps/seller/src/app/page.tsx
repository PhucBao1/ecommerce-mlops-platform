import Link from "next/link";

import { formatCents } from "@ecom/ui";

import { Page, Stat } from "@/components/parts";
import { SalesChart } from "@/components/sales-chart";
import { api, need } from "@/lib/api";

const LOW_STOCK = 5;

export default async function HomePage() {
  const { catalog, orders, payments } = await api();
  const [sales, balance, products, returns] = await Promise.all([
    orders.GET("/v1/seller/sales", { params: { query: { days: 30 } } }).then(need),
    payments.GET("/v1/seller/balance").then(need),
    catalog.GET("/v1/seller/products", { params: { query: { status: "ACTIVE", page_size: 100 } } }).then(need),
    orders.GET("/v1/seller/returns", { params: { query: { status: "REQUESTED", page_size: 100 } } }).then(need),
  ]);
  const ids = products.items.map((p) => p.default_variant_id).join(",");
  const stock = ids ? need(await orders.GET("/v1/seller/stock", { params: { query: { variant_ids: ids } } })).items : [];
  const available = new Map(stock.map((s) => [s.variant_id, s.available]));
  const low = products.items.map((p) => ({ ...p, left: available.get(p.default_variant_id) ?? 0 }))
    .filter((p) => p.left <= LOW_STOCK).sort((a, b) => a.left - b.left);
  const week = sales.by_day.slice(-7).reduce((sum, d) => sum + d.revenue_cents, 0);
  return (
    <Page title="Tổng quan">
      <dl className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Doanh thu 7 ngày" value={formatCents(week)} />
        <Stat label="Doanh thu 30 ngày" value={formatCents(sales.revenue_cents)} note={`${sales.orders} đơn, ${sales.units} sản phẩm`} />
        <Stat label="Đơn chờ gửi" value={String(sales.to_ship)} />
        <Stat label="Có thể rút" value={formatCents(balance.available_cents)} note={`Đang giữ ${formatCents(balance.held_cents)}`} />
      </dl>
      {returns.items.length ? (
        <p className="mt-3 text-sm"><Link href="/returns?status=REQUESTED" className="text-accent underline">{returns.items.length}{returns.next_page_token ? "+" : ""} yêu cầu trả hàng chờ trả lời</Link></p>
      ) : null}
      {sales.to_ship ? <p className="mt-3 text-sm"><Link href="/orders?to_ship=1" className="text-accent underline">Xem đơn chờ gửi</Link></p> : null}
      <section aria-labelledby="by-day" className="mt-8">
        <h2 id="by-day" className="text-lg font-semibold">Doanh thu 30 ngày gần đây</h2>
        <SalesChart days={sales.by_day} />
      </section>
      <div className="mt-8 grid gap-8 lg:grid-cols-2">
        <section aria-labelledby="best">
          <h2 id="best" className="text-lg font-semibold">Bán chạy</h2>
          {sales.by_product.length === 0 ? <p className="mt-2 text-sm text-muted">Chưa bán được sản phẩm nào.</p> : null}
          <ol className="mt-2 divide-y divide-border text-sm">
            {sales.by_product.slice(0, 5).map((p) => (
              <li key={p.variant_id} className="flex justify-between gap-4 py-2">
                <Link href={`/products/${p.product_id}`} lang="en" className="line-clamp-1 hover:underline">{p.title}</Link>
                <span className="shrink-0 tabular-nums">{p.units} cái, {formatCents(p.revenue_cents)}</span>
              </li>
            ))}
          </ol>
        </section>
        <section aria-labelledby="low">
          <h2 id="low" className="text-lg font-semibold">Sắp hết hàng</h2>
          {low.length === 0 ? <p className="mt-2 text-sm text-muted">Mọi sản phẩm đang bán đều còn trên {LOW_STOCK} cái.</p> : null}
          <ul className="mt-2 divide-y divide-border text-sm">
            {low.slice(0, 5).map((p) => (
              <li key={p.id} className="flex justify-between gap-4 py-2">
                <Link href={`/products/${p.id}`} lang="en" className="line-clamp-1 hover:underline">{p.title}</Link>
                <span className={`shrink-0 ${p.left <= 0 ? "text-danger" : "text-warning"}`}>{p.left <= 0 ? "Hết hàng" : `Còn ${p.left}`}</span>
              </li>
            ))}
          </ul>
          {low.length ? <p className="mt-2 text-sm"><Link href="/stock" className="text-accent underline">Nhập thêm hàng</Link></p> : null}
        </section>
      </div>
    </Page>
  );
}
