"use client";

import Link from "next/link";

import type { SearchItem } from "@ecom/api-client";
import { getTracker } from "@ecom/tracking";
import { ProductCard, ProductGrid } from "@ecom/ui";

export function SearchResults({ items, requestId, offset }: { items: SearchItem[]; requestId: string; offset: number }) {
  return (
    <ProductGrid>
      {items.map((p, i) => (
        <li
          key={p.id}
          onClickCapture={() =>
            getTracker().track("track.search_result.clicked.v1", {
              search_request_id: requestId, product_id: p.id, position: offset + i + 1,
            })
          }
        >
          <ProductCard
            Link={Link}
            href={`/p/${p.id}?source=search`}
            title={p.title}
            brand={p.brand}
            thumbnailUrl={p.thumbnail_url}
            priceCents={p.price_cents}
            ratingAvg={p.rating_avg}
            ratingCount={p.rating_count}
            badge={p.in_stock ? null : "Hết hàng"}
          />
        </li>
      ))}
    </ProductGrid>
  );
}
