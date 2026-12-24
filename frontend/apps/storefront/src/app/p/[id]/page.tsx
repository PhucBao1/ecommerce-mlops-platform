import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache, Suspense } from "react";

import { viewSource } from "@ecom/tracking";
import { TrackOnMount } from "@ecom/tracking/react";
import { formatCents, Rating } from "@ecom/ui";

import { AddToCart } from "@/components/add-to-cart";
import { Gallery } from "@/components/gallery";
import { ProductReviews } from "@/components/product-reviews";
import { Recommendations } from "@/components/recommendations";
import { categoryName, getProduct } from "@/lib/catalog";
import { getStock } from "@/lib/shop";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ source?: string; stars?: string; reviews?: string }> };

const loadProduct = cache(getProduct); // generateMetadata và trang dùng chung một lần gọi

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const product = await loadProduct((await params).id);
  return { title: product ? `${product.title} · Ecom Shop` : "Không tìm thấy sản phẩm" };
}

export default async function ProductPage({ params, searchParams }: Props) {
  const [{ id }, { source, stars, reviews }] = await Promise.all([params, searchParams]);
  const product = await loadProduct(id);
  if (!product) notFound();
  const stock = await getStock(product.default_variant_id);
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      <TrackOnMount event="track.product.viewed.v1" properties={{ product_id: id, source: viewSource(source) }} />
      <nav aria-label="Đường dẫn" className="text-sm text-muted">
        <Link href="/" className="hover:underline">Trang chủ</Link>
        {product.category_path.map((c) => (
          <span key={c.id}> / <Link href={`/c/${c.id}`} className="hover:underline">{categoryName(c)}</Link></span>
        ))}
      </nav>
      <div className="mt-4 grid gap-8 md:grid-cols-2">
        <Gallery images={product.images} title={product.title} />
        <section>
          {product.brand ? <p className="text-sm text-muted">{product.brand}</p> : null}
          <h1 lang="en" className="mt-1 text-xl font-semibold leading-snug">{product.title}</h1>
          <div className="mt-2"><Rating value={product.rating_avg} total={product.rating_count} /></div>
          <p className="mt-4 text-3xl font-semibold">{formatCents(product.price_cents)}</p>
          {product.seller ? <p className="mt-2 text-sm text-muted">Bán bởi {product.seller.name}</p> : null}
          <AddToCart variantId={product.default_variant_id} stock={stock} source={viewSource(source)} />
          <h2 className="mt-6 text-sm font-semibold">Điểm nổi bật</h2>
          <ul lang="en" className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
            {product.features.map((f, i) => <li key={i}>{f}</li>)}
          </ul>
        </section>
      </div>
      <div className="mt-10 grid gap-8 md:grid-cols-2">
        {product.attributes.length > 0 ? (
          <section>
            <h2 className="text-lg font-semibold">Thông số</h2>
            <dl lang="en" className="mt-3 divide-y divide-border rounded-ui border border-border text-sm">
              {product.attributes.map((a) => (
                <div key={a.key} className="grid grid-cols-[2fr_3fr] gap-3 px-3 py-2">
                  <dt className="text-muted">{a.key}</dt>
                  <dd className="break-words">{a.value}</dd>
                </div>
              ))}
            </dl>
          </section>
        ) : null}
        {product.description ? (
          <section>
            <h2 className="text-lg font-semibold">Mô tả</h2>
            <p lang="en" className="mt-3 whitespace-pre-line text-sm leading-relaxed">{product.description}</p>
          </section>
        ) : null}
      </div>
      <Suspense fallback={null}>
        <ProductReviews productId={id} source={viewSource(source)} pageToken={reviews}
          rating={["1", "2", "3", "4", "5"].includes(stars ?? "") ? Number(stars) : undefined} />
      </Suspense>
      <div className="mt-10">
        <Recommendations title="Sản phẩm tương tự" input={{ slot: "pdp.similar", product_id: id, top_k: 10 }} />
      </div>
    </main>
  );
}
