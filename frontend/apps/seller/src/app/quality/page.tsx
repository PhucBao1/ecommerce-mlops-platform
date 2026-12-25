import type { Metadata } from "next";
import Link from "next/link";

import { cellClass, Empty, Page, Pager, Table } from "@/components/parts";
import { api, need } from "@/lib/api";
import { PRODUCT_STATUS } from "@/lib/labels";

export const metadata: Metadata = { title: "Chất lượng tin đăng · Ecom Seller" };

export default async function QualityPage({ searchParams }: { searchParams: Promise<{ page_token?: string }> }) {
  const { page_token } = await searchParams;
  const list = need(await (await api()).enrichment.GET("/v1/seller/listing-quality", { params: { query: { page_token } } }));
  return (
    <Page title="Chất lượng tin đăng">
      <p className="mt-1 max-w-3xl text-sm text-muted">
        Khách lọc theo thuộc tính nên tin thiếu thông tin sẽ khó được tìm thấy. Tin thiếu nhiều thuộc tính bắt buộc nhất nằm trên đầu.{" "}
        {list.checked ? `${list.incomplete}/${list.checked} tin thuộc ngành đã kiểm (điện thoại, tai nghe, phụ kiện sạc, đồ bếp) còn thiếu.`
          : "Shop chưa có tin nào thuộc ngành đã kiểm (điện thoại, tai nghe, phụ kiện sạc, đồ bếp)."}
      </p>
      {list.items.length === 0 ? <Empty>Không có tin nào cần bổ sung.</Empty> : (
        <Table label="Tin cần bổ sung" columns={["Sản phẩm", "Thiếu, bắt buộc", "Thiếu, nên có", { right: "Gợi ý" }]}>
          {list.items.map((p) => (
            <tr key={p.product_id}>
              <td className={cellClass}>
                <Link href={`/products/${p.product_id}`} lang="en" className="line-clamp-2 hover:underline">{p.title}</Link>
                {p.status !== "ACTIVE" ? <span className="text-muted">{PRODUCT_STATUS[p.status as keyof typeof PRODUCT_STATUS]}</span> : null}
              </td>
              <td className={cellClass}>
                {p.missing_required.join(", ") || <span className="text-muted">{p.checked ? "Đủ" : "Ngành chưa kiểm"}</span>}
                {p.short_text ? <span className="block text-warning">Mô tả quá ngắn</span> : null}
              </td>
              <td className={`${cellClass} text-muted`}>{p.missing_optional.join(", ") || (p.checked ? "Đủ" : "")}</td>
              <td className={`${cellClass} whitespace-nowrap text-right`}>
                {p.suggestions ? <Link href={`/products/${p.product_id}#attributes`} className="text-accent underline">{p.suggestions} gợi ý</Link> : <span className="text-muted">Không có</span>}
              </td>
            </tr>
          ))}
        </Table>
      )}
      <Pager path="/quality" current={page_token} next={list.next_page_token} />
    </Page>
  );
}
