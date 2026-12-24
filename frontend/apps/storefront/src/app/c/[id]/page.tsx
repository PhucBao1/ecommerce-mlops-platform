import Link from "next/link";
import { notFound } from "next/navigation";

import { buttonClass } from "@ecom/ui";

import { ProductList } from "@/components/product-list";
import { categoryName, getCategories, getCategoryProducts, SORTS, type Sort } from "@/lib/catalog";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ sort?: string; page_token?: string }> };

export default async function CategoryPage({ params, searchParams }: Props) {
  const [{ id }, query] = await Promise.all([params, searchParams]);
  const sort: Sort = query.sort && query.sort in SORTS ? (query.sort as Sort) : "popular";
  const [categories, page] = await Promise.all([
    getCategories(2),
    getCategoryProducts(id, { sort, pageToken: query.page_token }),
  ]);
  const category = categories.find((c) => c.id === id);
  if (!category || !page) notFound();
  const parent = categories.find((c) => c.id === category.parent_id);
  const children = categories.filter((c) => c.parent_id === id).slice(0, 20);
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      <nav aria-label="Đường dẫn" className="text-sm text-muted">
        <Link href="/" className="hover:underline">Trang chủ</Link>
        {parent ? <> / <Link href={`/c/${parent.id}`} className="hover:underline">{categoryName(parent)}</Link></> : null}
      </nav>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-semibold">
          {categoryName(category)}{" "}
          <span className="text-base font-normal text-muted">{category.product_count.toLocaleString("vi-VN")} sản phẩm</span>
        </h1>
        <ul className="flex flex-wrap gap-1 text-sm" aria-label="Sắp xếp">
          {(Object.keys(SORTS) as Sort[]).map((s) => (
            <li key={s}>
              <Link
                href={`/c/${id}?sort=${s}`}
                aria-current={s === sort ? "true" : undefined}
                className={`inline-block rounded-ui px-2.5 py-1 ${s === sort ? "bg-accent text-accent-fg" : "hover:bg-surface"}`}
              >
                {SORTS[s]}
              </Link>
            </li>
          ))}
        </ul>
      </div>
      {children.length > 0 ? (
        <ul className="mt-4 flex flex-wrap gap-2">
          {children.map((c) => (
            <li key={c.id}>
              <Link href={`/c/${c.id}`} className="inline-block rounded-full border border-border px-3 py-1 text-sm hover:border-accent">
                {categoryName(c)}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="mt-6">
        <ProductList items={page.items} source="browse" />
      </div>
      <div className="mt-8 flex justify-center gap-3">
        {query.page_token ? <Link href={`/c/${id}?sort=${sort}`} className={buttonClass.secondary}>Về trang đầu</Link> : null}
        {page.nextPageToken ? (
          <Link href={`/c/${id}?sort=${sort}&page_token=${encodeURIComponent(page.nextPageToken)}`} className={buttonClass.primary}>
            Trang tiếp
          </Link>
        ) : null}
      </div>
    </main>
  );
}
