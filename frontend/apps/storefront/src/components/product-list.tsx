import Link from "next/link";

import type { ProductSummary } from "@ecom/api-client";
import { ProductCard, ProductGrid } from "@ecom/ui";
import type { ViewSource } from "@ecom/tracking";

export function ProductList({ items, source }: { items: ProductSummary[]; source: ViewSource }) {
  return (
    <ProductGrid>
      {items.map((p) => (
        <li key={p.id}>
          <ProductCard
            Link={Link}
            href={`/p/${p.id}?source=${source}`}
            title={p.title}
            brand={p.brand}
            thumbnailUrl={p.thumbnail_url}
            priceCents={p.price_cents}
            ratingAvg={p.rating_avg}
            ratingCount={p.rating_count}
          />
        </li>
      ))}
    </ProductGrid>
  );
}
