import "server-only";

import { catalogClient, type CategoryNode, type ProductDetail, type ProductSummary } from "@ecom/api-client";

const client = (revalidate?: number) => catalogClient(process.env.CATALOG_URL ?? "http://catalog:8000", revalidate);

export const SORTS = {
  popular: "Phổ biến",
  price_asc: "Giá thấp → cao",
  price_desc: "Giá cao → thấp",
  newest: "Mới nhất",
} as const;
export type Sort = keyof typeof SORTS;

export const categoryName = (c: { name: string; name_vi: string | null }) => c.name_vi ?? c.name;

/** Trả null khi không có sản phẩm; service lỗi thì ném để trang hiện error.tsx, không nhầm với 404. */
export async function getProduct(id: string): Promise<ProductDetail | null> {
  const { data, response } = await client().GET("/v1/products/{product_id}", { params: { path: { product_id: id } } });
  if (response.status === 404) return null;
  if (!data) throw new Error(`catalog trả ${response.status}`);
  return data;
}

export async function getCategories(maxLevel = 1): Promise<CategoryNode[]> {
  const { data, response } = await client(300).GET("/v1/categories", { params: { query: { max_level: maxLevel } } });
  if (!data) throw new Error(`catalog trả ${response.status}`);
  return data.items;
}

export async function getCategoryProducts(
  id: string,
  opts: { sort?: Sort; pageSize?: number; pageToken?: string } = {},
): Promise<{ items: ProductSummary[]; nextPageToken: string | null } | null> {
  const { data, response } = await client().GET("/v1/categories/{category_id}/products", {
    params: {
      path: { category_id: id },
      query: { sort: opts.sort ?? "popular", page_size: opts.pageSize ?? 20, page_token: opts.pageToken },
    },
  });
  // 400: page_token cũ hoặc sửa tay trên URL → coi như không có trang này
  if (response.status === 404 || response.status === 400) return null;
  if (!data) throw new Error(`catalog trả ${response.status}`);
  return { items: data.items, nextPageToken: data.next_page_token ?? null };
}

/** Giữ thứ tự của `ids`; sản phẩm không còn bán thì bỏ. */
export async function getProducts(ids: string[]): Promise<ProductSummary[]> {
  if (ids.length === 0) return [];
  const { data, response } = await client().GET("/v1/products", { params: { query: { ids: ids.join(",") } } });
  if (!data) throw new Error(`catalog trả ${response.status}`);
  const byId = new Map(data.items.map((p) => [p.id, p]));
  return ids.flatMap((id) => byId.get(id) ?? []);
}
