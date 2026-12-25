import type { Metadata } from "next";
import Link from "next/link";

import { buttonClass, formatTime } from "@ecom/ui";

import { AdjustForm } from "@/components/adjust-form";
import { cellClass, Empty, inputClass, Page, Pager, Table, Thumb } from "@/components/parts";
import { api, need } from "@/lib/api";
import { REASON } from "@/lib/labels";

export const metadata: Metadata = { title: "Tồn kho · Ecom Seller" };

export default async function StockPage({ searchParams }: { searchParams: Promise<{ q?: string; page_token?: string }> }) {
  const { q, page_token } = await searchParams;
  const { catalog, orders } = await api();
  const products = need(await catalog.GET("/v1/seller/products", { params: { query: { q, page_token } } }));
  const ids = products.items.map((p) => p.default_variant_id).join(",");
  const [stock, log] = await Promise.all([
    ids ? orders.GET("/v1/seller/stock", { params: { query: { variant_ids: ids } } }).then(need) : { items: [] },
    orders.GET("/v1/seller/stock/adjustments", { params: { query: { limit: 20 } } }).then(need),
  ]);
  const levels = new Map(stock.items.map((s) => [s.variant_id, s]));
  const titles = new Map(products.items.map((p) => [p.default_variant_id, p.title]));
  return (
    <Page title="Tồn kho">
      <form className="mt-4 flex gap-2" role="search">
        <input name="q" defaultValue={q} aria-label="Tìm theo tên" placeholder="Tìm theo tên" className={`${inputClass} max-w-xs`} />
        <button className={buttonClass.secondary}>Tìm</button>
      </form>
      {products.items.length === 0 ? <Empty>Không có sản phẩm nào khớp.</Empty> : (
        <Table label="Tồn kho" columns={["Sản phẩm", { right: "Trong kho" }, { right: "Đang giữ" }, { right: "Bán được" }, "Điều chỉnh"]}>
          {products.items.map((p) => {
            const s = levels.get(p.default_variant_id);
            const left = s?.available ?? 0;
            return (
              <tr key={p.id}>
                <td className={cellClass}>
                  <Link href={`/products/${p.id}`} className="flex items-center gap-3 hover:underline">
                    <Thumb url={p.thumbnail_url} /><span lang="en" className="line-clamp-2">{p.title}</span>
                  </Link>
                </td>
                <td className={`${cellClass} text-right tabular-nums`}>{s?.on_hand ?? 0}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{s?.reserved ?? 0}</td>
                <td className={`${cellClass} text-right tabular-nums ${left <= 0 ? "text-danger" : left <= 5 ? "text-warning" : ""}`}>{left <= 0 ? "Hết hàng" : left}</td>
                <td className={cellClass}><AdjustForm variantId={p.default_variant_id} title={p.title} /></td>
              </tr>
            );
          })}
        </Table>
      )}
      <Pager path="/stock" query={{ q }} current={page_token} next={products.next_page_token} />
      <section aria-labelledby="log" className="mt-8">
        <h2 id="log" className="text-lg font-semibold">Điều chỉnh gần đây</h2>
        {log.items.length === 0 ? <p className="mt-2 text-sm text-muted">Chưa có lần điều chỉnh nào.</p> : (
          <Table label="Điều chỉnh gần đây" columns={["Lúc", "Sản phẩm", "Lý do", { right: "Số lượng" }, { right: "Trong kho sau đó" }]}>
            {log.items.map((a) => (
              <tr key={a.id}>
                <td className={`${cellClass} whitespace-nowrap text-muted`}>{formatTime(a.created_at)}</td>
                <td className={cellClass}><span lang="en" className="line-clamp-1">{titles.get(a.variant_id) ?? a.variant_id}</span></td>
                <td className={`${cellClass} whitespace-nowrap`}>{REASON[a.reason]}{a.by_agent ? " (trợ lý, bạn đã duyệt)" : ""}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{a.quantity > 0 ? `+${a.quantity}` : a.quantity}</td>
                <td className={`${cellClass} text-right tabular-nums`}>{a.on_hand_after}</td>
              </tr>
            ))}
          </Table>
        )}
      </section>
    </Page>
  );
}
