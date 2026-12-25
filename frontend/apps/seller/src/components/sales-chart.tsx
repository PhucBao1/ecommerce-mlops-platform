"use client";

import { useState } from "react";

import type { SellerSales } from "@ecom/api-client";
import { formatCents } from "@ecom/ui";

const day = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", timeZone: "UTC" });
const label = (iso: string) => day.format(new Date(iso));

/** Doanh thu theo ngày. Một chuỗi số nên không cần chú giải; rê chuột hoặc dùng phím để xem từng ngày. */
export function SalesChart({ days }: { days: SellerSales["by_day"] }) {
  const [active, setActive] = useState<number | null>(null);
  const max = Math.max(...days.map((d) => d.revenue_cents));
  if (max === 0) return <p className="mt-3 text-sm text-muted">Chưa có đơn nào trong thời gian này.</p>;
  const shown = active === null ? null : days[active]!;
  return (
    <figure className="mt-3">
      <figcaption aria-live="polite" className="h-5 text-sm text-muted">
        {shown ? `${label(shown.day)}: ${formatCents(shown.revenue_cents)}, ${shown.units} sản phẩm` : `Cao nhất ${formatCents(max)}/ngày`}
      </figcaption>
      <div className="mt-2 flex h-40 items-stretch gap-0.5 border-b border-border" onMouseLeave={() => setActive(null)}>
        {days.map((d, i) => (
          <button key={d.day} type="button" onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}
            aria-label={`${label(d.day)}: ${formatCents(d.revenue_cents)}`} className="flex min-w-0 flex-1 items-end justify-center">
            <span className={`w-full max-w-6 rounded-t bg-accent ${active !== null && active !== i ? "opacity-50" : ""}`}
              style={{ height: d.revenue_cents ? `max(2px, ${(d.revenue_cents / max) * 100}%)` : 0 }} />
          </button>
        ))}
      </div>
      <div aria-hidden className="mt-1 flex justify-between text-xs text-muted">
        <span>{label(days[0]!.day)}</span><span>{label(days.at(-1)!.day)}</span>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-muted">Xem dạng bảng</summary>
        <table className="mt-2 w-full max-w-sm">
          <thead className="text-left text-muted"><tr><th className="font-medium">Ngày</th><th className="text-right font-medium">Sản phẩm</th><th className="text-right font-medium">Doanh thu</th></tr></thead>
          <tbody>
            {days.filter((d) => d.units).map((d) => (
              <tr key={d.day}><td>{label(d.day)}</td><td className="text-right tabular-nums">{d.units}</td><td className="text-right tabular-nums">{formatCents(d.revenue_cents)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
