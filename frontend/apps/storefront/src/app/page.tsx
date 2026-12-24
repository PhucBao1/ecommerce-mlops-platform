import Link from "next/link";

import { AgentPanel } from "@ecom/ui/agent-panel";

import { ProductList } from "@/components/product-list";
import { Recommendations } from "@/components/recommendations";
import { categoryName, getCategories, getCategoryProducts } from "@/lib/catalog";

export default async function HomePage() {
  const categories = await getCategories(1);
  const roots = categories.filter((c) => c.level === 0);
  const shelves = await Promise.all(
    roots.map(async (root) => ({ root, products: await getCategoryProducts(root.id, { pageSize: 10 }) })),
  );
  return (
    <main className="mx-auto max-w-6xl space-y-10 px-4 py-6">
      <section aria-label="Danh mục" className="rounded-ui bg-surface p-5">
        <h1 className="text-2xl font-semibold">Bạn đang tìm gì hôm nay?</h1>
        <ul className="mt-4 flex flex-wrap gap-2">
          {categories
            .filter((c) => c.level === 1)
            .sort((a, b) => b.product_count - a.product_count)
            .slice(0, 14)
            .map((c) => (
              <li key={c.id}>
                <Link href={`/c/${c.id}`} className="inline-block rounded-full border border-border bg-bg px-3 py-1 text-sm hover:border-accent hover:text-accent">
                  {categoryName(c)}
                </Link>
              </li>
            ))}
        </ul>
      </section>
      <Recommendations title="Gợi ý cho bạn" input={{ slot: "home.for_you", top_k: 10 }} />
      {shelves.length === 0 ? <p className="text-muted">Chưa có sản phẩm nào. Nạp dữ liệu bằng `make seed`.</p> : null}
      {shelves.map(({ root, products }) => (
        <section key={root.id} aria-labelledby={`shelf-${root.id}`}>
          <div className="mb-3 flex items-baseline justify-between gap-4">
            <h2 id={`shelf-${root.id}`} className="text-lg font-semibold">
              {categoryName(root)}
            </h2>
            <Link href={`/c/${root.id}`} className="shrink-0 text-sm text-accent hover:underline">
              Xem tất cả {root.product_count.toLocaleString("vi-VN")}
            </Link>
          </div>
          <ProductList items={products?.items ?? []} source="browse" />
        </section>
      ))}
      <AgentPanel />
    </main>
  );
}
