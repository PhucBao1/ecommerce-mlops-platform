"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  ["/", "Tổng quan"], ["/products", "Sản phẩm"], ["/quality", "Chất lượng tin đăng"], ["/stock", "Tồn kho"], ["/orders", "Đơn hàng"],
  ["/returns", "Trả hàng"], ["/coupons", "Mã giảm giá"], ["/revenue", "Doanh thu"], ["/changes", "Lịch sử thay đổi"],
] as const;

export function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Kênh người bán" className="border-b border-border">
      <ul className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4">
        {LINKS.map(([href, label]) => {
          const current = href === "/" ? path === "/" : path.startsWith(href);
          return (
            <li key={href}>
              <Link href={href} aria-current={current ? "page" : undefined}
                className={`block whitespace-nowrap border-b-2 px-3 py-2.5 text-sm ${current ? "border-accent font-medium" : "border-transparent text-muted hover:text-fg"}`}>
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
