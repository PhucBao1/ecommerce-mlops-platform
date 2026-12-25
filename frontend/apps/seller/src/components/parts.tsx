import Link from "next/link";
import type { ReactNode } from "react";

import { buttonClass } from "@ecom/ui";

/** Ô nhập chưa định bề rộng; `inputClass` rộng hết cỡ. */
export const fieldClass = "rounded-ui border border-border bg-bg px-3 py-2 text-sm";
export const inputClass = `w-full ${fieldClass}`;
export const cellClass = "px-3 py-2.5 align-top";

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      <div className="flex items-start justify-between gap-4">
        <h1 className="line-clamp-2 min-w-0 text-2xl font-semibold" title={title}>{title}</h1>
        <div className="shrink-0">{actions}</div>
      </div>
      {children}
    </main>
  );
}

export function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-ui border border-border p-4">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
      {note ? <dd className="mt-1 text-xs text-muted">{note}</dd> : null}
    </div>
  );
}

/** Bảng cuộn ngang trên màn hẹp. Cột có `right` canh phải (số). */
export function Table({ label, columns, children }: { label: string; columns: (string | { right: string })[]; children: ReactNode }) {
  return (
    <div className="mt-4 overflow-x-auto rounded-ui border border-border">
      <table aria-label={label} className="w-full text-sm">
        <thead className="bg-surface text-left text-muted">
          <tr>
            {columns.map((c, i) => (
              <th key={i} scope="col" className={`whitespace-nowrap px-3 py-2 font-medium ${typeof c === "string" ? "" : "text-right"}`}>
                {typeof c === "string" ? c : c.right}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">{children}</tbody>
      </table>
    </div>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="mt-6 text-muted">{children}</p>;

/** `query`: bộ lọc đang chọn, giữ lại khi sang trang. */
export function Pager({ path, query = {}, current, next }: { path: string; query?: Record<string, string | undefined>; current?: string; next?: string | null }) {
  const href = (token?: string) => {
    const params = new URLSearchParams(Object.entries({ ...query, page_token: token }).filter((e): e is [string, string] => !!e[1]));
    return params.size ? `${path}?${params}` : path;
  };
  if (!current && !next) return null;
  return (
    <div className="mt-5 flex justify-center gap-3">
      {current ? <Link href={href()} className={buttonClass.secondary}>Về trang đầu</Link> : null}
      {next ? <Link href={href(next)} className={buttonClass.primary}>Trang tiếp</Link> : null}
    </div>
  );
}

export function Thumb({ url }: { url: string | null }) {
  return url ? (
    // eslint-disable-next-line @next/next/no-img-element -- ảnh nhỏ từ máy chủ ngoài, không tối ưu qua Next
    <img src={url} alt="" loading="lazy" className="size-12 shrink-0 rounded-ui bg-white object-contain p-1" />
  ) : <span aria-hidden className="size-12 shrink-0 rounded-ui bg-surface" />;
}
