import type { Metadata } from "next";
import Link from "next/link";

import { formatTime } from "@ecom/ui";

import { ActionButton } from "@/components/action-button";
import { cellClass, Empty, Page, Pager, Table } from "@/components/parts";
import { api, need } from "@/lib/api";
import { ACTION, changeLines } from "@/lib/labels";

export const metadata: Metadata = { title: "Lịch sử thay đổi · Ecom Seller" };

export default async function ChangesPage({ searchParams }: { searchParams: Promise<{ product_id?: string; page_token?: string }> }) {
  const { product_id, page_token } = await searchParams;
  const list = need(await (await api()).catalog.GET("/v1/seller/changes", { params: { query: { product_id, page_token } } }));
  return (
    <Page title="Lịch sử thay đổi">
      <p className="mt-1 text-sm text-muted">
        Thay đổi về sản phẩm và giá. Thay đổi tồn kho xem ở trang <Link href="/stock" className="text-accent underline">Tồn kho</Link>.
        {product_id ? <> Đang lọc theo một sản phẩm, <Link href="/changes" className="text-accent underline">xem tất cả</Link>.</> : null}
      </p>
      {list.items.length === 0 ? <Empty>Chưa có thay đổi nào.</Empty> : (
        <Table label="Lịch sử thay đổi" columns={["Lúc", "Sản phẩm", "Thay đổi", ""]}>
          {list.items.map((c) => (
            <tr key={c.id}>
              <td className={`${cellClass} whitespace-nowrap text-muted`}>{formatTime(c.created_at)}</td>
              <td className={cellClass}><Link href={`/products/${c.product_id}`} lang="en" className="line-clamp-2 hover:underline">{c.title}</Link></td>
              <td className={cellClass}>
                <span className="font-medium">{ACTION[c.action]}</span>{c.actor.type === "agent" ? " (trợ lý, bạn đã duyệt)" : c.actor.type === "system" ? " (sàn tự điền từ nội dung sản phẩm)" : ""}
                {changeLines(c).map((l) => <span key={l} className="line-clamp-2 text-muted">{l}</span>)}
              </td>
              <td className={`${cellClass} text-right`}>
                {c.can_undo ? <ActionButton url={`/api/catalog/changes/${c.id}:undo`} label="Hoàn tác" name={`Hoàn tác: ${ACTION[c.action]}, ${c.title}`} />
                  : c.undone ? <span className="text-muted">Đã hoàn tác</span> : null}
              </td>
            </tr>
          ))}
        </Table>
      )}
      <Pager path="/changes" query={{ product_id }} current={page_token} next={list.next_page_token} />
    </Page>
  );
}
