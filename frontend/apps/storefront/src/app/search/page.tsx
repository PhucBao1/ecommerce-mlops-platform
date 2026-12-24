import type { Metadata } from "next";
import Form from "next/form";
import Link from "next/link";

import { TrackOnMount } from "@ecom/tracking/react";
import { buttonClass, formatCents } from "@ecom/ui";

import { SearchResults } from "@/components/search-results";
import { parseSearchParams, search, searchHref, SEARCH_SORTS, type SearchSort } from "@/lib/search";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export const metadata: Metadata = { title: "Tìm kiếm · Ecom Shop", robots: { index: false } };

const field = "w-full rounded-ui border border-border bg-surface px-2 py-1.5 text-sm";

export default async function SearchPage({ searchParams }: Props) {
  const params = parseSearchParams(await searchParams);
  const result = params.q ? await search(params) : null;
  if (!result) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-xl font-semibold">{params.q ? "Không đọc được trang kết quả này" : "Bạn muốn tìm gì?"}</h1>
        {params.q ? (
          <Link href={searchHref({ ...params, pageToken: undefined })} className={`mt-4 ${buttonClass.primary}`}>Về trang đầu</Link>
        ) : (
          <p className="mt-2 text-muted">Gõ tên sản phẩm bằng tiếng Việt hoặc tiếng Anh vào ô tìm kiếm.</p>
        )}
      </main>
    );
  }
  const { understood, facets } = result;
  // Giá suy ra từ câu gõ ("dưới $50") hiện luôn trong bộ lọc (US-1.2)
  const min = params.min ?? (understood.min_price_cents === null ? undefined : understood.min_price_cents / 100);
  const max = params.max ?? (understood.max_price_cents === null ? undefined : understood.max_price_cents / 100);
  const priceFromQuery = params.min === undefined && params.max === undefined && (min !== undefined || max !== undefined);
  const brands = [...new Set([...params.brands, ...facets.brands.map((b) => b.value)])];
  const brandCount = new Map(facets.brands.map((b) => [b.value, b.count]));
  const categories = facets.categories.map((c) => {
    const [id = "", name = ""] = c.value.split("|", 2);
    return { id, name, count: c.count };
  });
  const active = [
    params.category && "category", params.brands.length > 0 && "brand", (min ?? max) !== undefined && "price",
    params.inStock && "in_stock", params.sort !== "relevance" && "sort",
  ].filter((f): f is string => !!f);
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      {params.pageToken ? null : (
        <TrackOnMount
          event="track.search.submitted.v1"
          properties={{
            search_request_id: result.search_request_id, ranker_version: result.ranker_version,
            result_count: result.total, filters: active,
          }}
        />
      )}
      <h1 className="text-xl font-semibold">
        Kết quả cho “{params.q}” <span className="text-base font-normal text-muted">{result.total} sản phẩm</span>
      </h1>
      {priceFromQuery ? (
        <p className="mt-1 text-sm text-muted">
          Đã lọc giá {min !== undefined ? `từ ${formatCents(min * 100)} ` : ""}
          {max !== undefined ? `đến ${formatCents(max * 100)}` : ""} theo câu bạn gõ.
        </p>
      ) : null}
      <div className="mt-5 grid gap-6 lg:grid-cols-[14rem_1fr]">
        {/* Form GET: bộ lọc nằm trên URL nên Back/Forward và chia sẻ liên kết đều đúng (US-1.3 AC1) */}
        <Form action="/search" key={searchHref(params)} aria-label="Bộ lọc" className="self-start">
          <input type="hidden" name="q" value={params.q} />
          {/* Màn hẹp: gập lại để thấy kết quả ngay; màn rộng luôn mở */}
          <input type="checkbox" id="show-filters" className="peer sr-only lg:hidden" />
          <label htmlFor="show-filters" className={`cursor-pointer peer-focus-visible:outline-2 lg:hidden ${buttonClass.secondary}`}>
            Bộ lọc{active.length > 0 ? ` (${active.length})` : ""}
          </label>
          <div className="mt-4 hidden space-y-5 peer-checked:block lg:mt-0 lg:block">
            <div>
              <label htmlFor="sort" className="text-sm font-medium">Sắp xếp</label>
              <select id="sort" name="sort" defaultValue={params.sort} className={`mt-1 ${field}`}>
                {(Object.keys(SEARCH_SORTS) as SearchSort[]).map((s) => <option key={s} value={s}>{SEARCH_SORTS[s]}</option>)}
              </select>
            </div>
            <fieldset>
              <legend className="text-sm font-medium">Giá (USD)</legend>
              <div className="mt-1 flex items-center gap-2">
                <input name="min" type="number" min={0} step="any" inputMode="decimal" placeholder="Từ" aria-label="Giá từ" defaultValue={min} className={field} />
                <input name="max" type="number" min={0} step="any" inputMode="decimal" placeholder="Đến" aria-label="Giá đến" defaultValue={max} className={field} />
              </div>
            </fieldset>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" name="in_stock" value="1" defaultChecked={params.inStock} /> Chỉ hiện còn hàng
            </label>
            {categories.length > 0 || params.category ? (
              <div>
                <label htmlFor="category" className="text-sm font-medium">Danh mục</label>
                <select id="category" name="category" defaultValue={params.category ?? ""} className={`mt-1 ${field}`}>
                  <option value="">Tất cả</option>
                  {params.category && !categories.some((c) => c.id === params.category) ? (
                    <option value={params.category}>Danh mục đang chọn</option>
                  ) : null}
                  {categories.map((c) => <option key={c.id} value={c.id}>{`${c.name} (${c.count})`}</option>)}
                </select>
              </div>
            ) : null}
            {brands.length > 0 ? (
              <fieldset>
                <legend className="text-sm font-medium">Thương hiệu</legend>
                <ul className="mt-1 space-y-1">
                  {brands.map((b) => (
                    <li key={b}>
                      <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" name="brand" value={b} defaultChecked={params.brands.includes(b)} />
                        <span className="truncate">{b}</span>
                        <span className="ml-auto text-xs text-muted">{brandCount.get(b) ?? 0}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              </fieldset>
            ) : null}
            <div className="flex gap-2">
              <button type="submit" className={buttonClass.primary}>Áp dụng</button>
              {active.length > 0 ? (
                <Link href={`/search?q=${encodeURIComponent(params.q)}`} className={buttonClass.secondary}>Xóa lọc</Link>
              ) : null}
            </div>
          </div>
        </Form>
        <section aria-label="Kết quả">
          {result.items.length > 0 ? (
            <SearchResults items={result.items} requestId={result.search_request_id} offset={pageOffset(params.pageToken)} />
          ) : (
            <div className="rounded-ui bg-surface p-6">
              <p className="font-medium">Không có sản phẩm nào khớp.</p>
              {active.length > 0 ? <p className="mt-1 text-sm text-muted">Thử bỏ bớt bộ lọc.</p> : null}
              {result.suggestions?.length ? (
                <>
                  <p className="mt-3 text-sm">Có phải bạn muốn tìm:</p>
                  <ul className="mt-2 flex flex-wrap gap-2">
                    {result.suggestions.map((s) => (
                      <li key={s}>
                        <Link href={`/search?q=${encodeURIComponent(s)}`} className="inline-block rounded-full border border-border bg-bg px-3 py-1 text-sm hover:border-accent">{s}</Link>
                      </li>
                    ))}
                  </ul>
                </>
              ) : null}
            </div>
          )}
          <div className="mt-8 flex justify-center gap-3">
            {params.pageToken ? <Link href={searchHref(params)} className={buttonClass.secondary}>Về trang đầu</Link> : null}
            {result.next_page_token ? (
              <Link href={searchHref(params, { pageToken: result.next_page_token })} className={buttonClass.primary}>Trang tiếp</Link>
            ) : null}
          </div>
        </section>
      </div>
    </main>
  );
}

/** page_token là vị trí bắt đầu do service mã hóa; chỉ dùng để tính `position` cho tracking. */
function pageOffset(token: string | undefined): number {
  try {
    const value = JSON.parse(Buffer.from(token ?? "", "base64url").toString()) as unknown;
    const first = Array.isArray(value) ? value[0] : 0;
    return typeof first === "number" ? first : 0;
  } catch {
    return 0;
  }
}
