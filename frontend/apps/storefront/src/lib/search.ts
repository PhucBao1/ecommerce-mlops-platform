import "server-only";

import { cookies } from "next/headers";

import { searchClient, type SearchResponse } from "@ecom/api-client";

import { VISITOR_COOKIE } from "@/lib/visitor";

const url = () => process.env.SEARCH_URL ?? "http://search:8000";

export const SEARCH_SORTS = {
  relevance: "Liên quan nhất",
  price_asc: "Giá thấp → cao",
  price_desc: "Giá cao → thấp",
  rating: "Đánh giá cao",
} as const;
export type SearchSort = keyof typeof SEARCH_SORTS;

export interface SearchParams {
  q: string;
  category?: string;
  brands: string[];
  /** Đô la nguyên trên URL, đổi sang cent khi gọi service */
  min?: number;
  max?: number;
  inStock: boolean;
  sort: SearchSort;
  pageToken?: string;
}

type Raw = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v)?.trim() || undefined;
const dollars = (v: string | undefined) => {
  const n = Number(v);
  return v && Number.isFinite(n) && n >= 0 ? n : undefined;
};

/** URL là nguồn trạng thái duy nhất của trang kết quả (US-1.3 AC1): sửa tay hỏng thì bỏ qua phần hỏng. */
export function parseSearchParams(raw: Raw): SearchParams {
  const sort = one(raw.sort);
  return {
    q: (one(raw.q) ?? "").slice(0, 200),
    category: one(raw.category),
    brands: [raw.brand ?? []].flat().filter(Boolean).slice(0, 20),
    min: dollars(one(raw.min)),
    max: dollars(one(raw.max)),
    inStock: one(raw.in_stock) === "1",
    sort: sort && sort in SEARCH_SORTS ? (sort as SearchSort) : "relevance",
    pageToken: one(raw.page_token),
  };
}

export function searchHref(params: SearchParams, change: Partial<SearchParams> = {}): string {
  const p = { ...params, pageToken: undefined, ...change };
  const out = new URLSearchParams({ q: p.q });
  if (p.category) out.set("category", p.category);
  for (const b of p.brands) out.append("brand", b);
  if (p.min !== undefined) out.set("min", String(p.min));
  if (p.max !== undefined) out.set("max", String(p.max));
  if (p.inStock) out.set("in_stock", "1");
  if (p.sort !== "relevance") out.set("sort", p.sort);
  if (p.pageToken) out.set("page_token", p.pageToken);
  return `/search?${out}`;
}

/** Null khi service từ chối tham số (400), ví dụ page_token cũ. */
export async function search(p: SearchParams): Promise<SearchResponse | null> {
  const jar = await cookies();
  const { data, response } = await searchClient(url(), jar.get("ecom_sid")?.value, jar.get(VISITOR_COOKIE)?.value).GET("/v1/search", {
    params: {
      query: {
        q: p.q,
        category_id: p.category,
        brand: p.brands.length ? p.brands : undefined,
        min_price_cents: p.min === undefined ? undefined : Math.round(p.min * 100),
        max_price_cents: p.max === undefined ? undefined : Math.round(p.max * 100),
        in_stock: p.inStock || undefined,
        sort: p.sort,
        page_token: p.pageToken,
      },
    },
  });
  if (response.status === 400) return null;
  if (!data) throw new Error(`search trả ${response.status}`);
  return data;
}

export async function suggest(q: string) {
  const { data } = await searchClient(url()).GET("/v1/search/suggest", { params: { query: { q: q.slice(0, 200) } } });
  return data?.items ?? [];
}
