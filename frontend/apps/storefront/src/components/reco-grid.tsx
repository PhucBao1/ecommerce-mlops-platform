"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { getTracker, type RecoSlot } from "@ecom/tracking";
import { ProductCard, ProductGrid } from "@ecom/ui";

import type { RecoItem } from "@/lib/recommend";

type Props = { meta: { recommendation_id: string; slot: RecoSlot; model_version: string }; items: RecoItem[] };

/** Lưới gợi ý: ghi một lượt hiển thị khi khối vào khung nhìn, và lượt bấm kèm vị trí. */
export function RecoGrid({ meta, items }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useRef(false);

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting || seen.current) return;
      seen.current = true;
      observer.disconnect();
      getTracker().track("track.recommendation.impressed.v1", { ...meta, product_ids: items.map((i) => i.product.id) });
    });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, [meta, items]);

  return (
    <div ref={ref}>
      <ProductGrid>
        {items.map(({ product: p, reason }, i) => (
          <li
            key={p.id}
            className="flex flex-col"
            onClickCapture={() =>
              getTracker().track("track.recommendation.clicked.v1", {
                recommendation_id: meta.recommendation_id, product_id: p.id, position: i + 1,
              })
            }
          >
            <div className="flex-1">
              <ProductCard
                Link={Link}
                href={`/p/${p.id}?source=reco`}
                title={p.title}
                brand={p.brand}
                thumbnailUrl={p.thumbnail_url}
                priceCents={p.price_cents}
                ratingAvg={p.rating_avg}
                ratingCount={p.rating_count}
              />
            </div>
            <p className="mt-1.5 line-clamp-2 text-xs text-muted">{reason}</p>
          </li>
        ))}
      </ProductGrid>
    </div>
  );
}
