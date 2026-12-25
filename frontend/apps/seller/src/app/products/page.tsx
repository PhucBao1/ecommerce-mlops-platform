import type { Metadata } from "next";
import Link from "next/link";

import type { SellerProduct } from "@ecom/api-client";
import { buttonClass, formatCents, formatTime } from "@ecom/ui";

import { cellClass, Empty, inputClass, Page, Pager, Table, Thumb } from "@/components/parts";
import { api, need } from "@/lib/api";
import { PRODUCT_STATUS } from "@/lib/labels";

export const metadata: Metadata = { title: "Sản phẩm · Ecom Seller" };

type Query = { q?: string; status?: string; page_token?: string };

export default async function ProductsPage({ searchParams }: { searchParams: Promise<Query> }) {
  const { q, status, page_token } = await searchParams;
  const wanted = status && Object.hasOwn(PRODUCT_STATUS, status) ? (status as SellerProduct["status"]) : undefined;
  const list = need(await (await api()).catalog.GET("/v1/seller/products", { params: { query: { q, status: wanted, page_token } } }));
  return (
    <Page title="Sản phẩm" actions={<Link href="/products/new" className={buttonClass.primary}>Đăng sản phẩm</Link>}>
      <form className="mt-4 flex flex-wrap gap-2" role="search">
        <input name="q" defaultValue={q} aria-label="Tìm theo tên" placeholder="Tìm theo tên" className={`${inputClass} max-w-xs`} />
        <select name="status" defaultValue={wanted ?? ""} aria-label="Trạng thái" className={`${inputClass} max-w-40`}>
          <option value="">Mọi trạng thái</option>
          {Object.entries(PRODUCT_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <button className={buttonClass.secondary}>Lọc</button>
      </form>
      {list.items.length === 0 ? <Empty>Không có sản phẩm nào khớp.</Empty> : (
        <Table label="Sản phẩm" columns={["Sản phẩm", { right: "Giá" }, "Trạng thái", { right: "Đánh giá" }, "Cập nhật"]}>
          {list.items.map((p) => (
            <tr key={p.id}>
              <td className={cellClass}>
                <Link href={`/products/${p.id}`} className="flex items-center gap-3 hover:underline">
                  <Thumb url={p.thumbnail_url} /><span lang="en" className="line-clamp-2">{p.title}</span>
                </Link>
              </td>
              <td className={`${cellClass} text-right tabular-nums`}>{formatCents(p.price_cents)}</td>
              <td className={`${cellClass} whitespace-nowrap`}>{PRODUCT_STATUS[p.status]}</td>
              <td className={`${cellClass} whitespace-nowrap text-right tabular-nums`}>{p.rating_count ? `${p.rating_avg.toFixed(1)} (${p.rating_count})` : "—"}</td>
              <td className={`${cellClass} whitespace-nowrap text-muted`}>{formatTime(p.updated_at)}</td>
            </tr>
          ))}
        </Table>
      )}
      <Pager path="/products" query={{ q, status: wanted }} current={page_token} next={list.next_page_token} />
    </Page>
  );
}
