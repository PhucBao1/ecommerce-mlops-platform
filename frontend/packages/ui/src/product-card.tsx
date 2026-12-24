import type { ComponentType, ReactNode } from "react";

import { formatCents } from "./money";
import { Rating } from "./rating";

type LinkProps = { href: string; className?: string; children: ReactNode };

export interface ProductCardProps {
  href: string;
  title: string;
  brand?: string | null;
  thumbnailUrl: string | null;
  priceCents: number;
  ratingAvg: number;
  ratingCount: number;
  /** Nhãn góc ảnh, ví dụ "Hết hàng" */
  badge?: string | null;
  /** Component liên kết của app (next/link); ui không phụ thuộc Next */
  Link?: ComponentType<LinkProps>;
}

const PlainLink = (props: LinkProps) => <a {...props} />;

export function ProductCard({ href, title, brand, thumbnailUrl, priceCents, ratingAvg, ratingCount, badge, Link = PlainLink }: ProductCardProps) {
  return (
    <Link
      href={href}
      className="group flex h-full flex-col overflow-hidden rounded-ui border border-border bg-bg transition-shadow hover:shadow-md"
    >
      <span className="relative block aspect-square bg-white">
        {thumbnailUrl ? (
          <img src={thumbnailUrl} alt="" loading="lazy" className="absolute inset-0 size-full object-contain p-3 transition-transform group-hover:scale-[1.03]" />
        ) : (
          <span className="flex size-full items-center justify-center text-xs text-muted">Không có ảnh</span>
        )}
        {badge ? (
          <span className="absolute left-2 top-2 rounded-ui bg-primary px-2 py-0.5 text-xs font-medium text-primary-fg">{badge}</span>
        ) : null}
      </span>
      <span className="flex flex-1 flex-col gap-1 p-3">
        {brand ? <span className="truncate text-xs text-muted">{brand}</span> : null}
        <span lang="en" className="line-clamp-2 text-sm leading-snug" title={title}>
          {title}
        </span>
        <span className="mt-auto pt-1 text-base font-semibold">{formatCents(priceCents)}</span>
        <Rating value={ratingAvg} total={ratingCount} />
      </span>
    </Link>
  );
}

export function ProductGrid({ children }: { children: ReactNode }) {
  return <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">{children}</ul>;
}
