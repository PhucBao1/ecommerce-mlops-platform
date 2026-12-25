import "server-only";

import { catalogClient, enrichmentClient, orderClient, paymentClient, sellerCatalogClient, type CategoryNode } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";

export const SERVICES = {
  catalog: () => process.env.CATALOG_URL ?? "http://catalog:8000",
  orders: () => process.env.CART_ORDER_URL ?? "http://cart-order:8000",
  enrichment: () => process.env.ENRICHMENT_URL ?? "http://enrichment:8000",
  payments: () => process.env.PAYMENT_URL ?? "http://payment-sim:8000",
};

/** Client các service bằng token của người bán đang đăng nhập. */
export async function api() {
  const token = await getAccessToken(APP);
  if (!token) throw new Error("Phiên đăng nhập đã hết hạn");
  return {
    catalog: sellerCatalogClient(SERVICES.catalog(), token),
    orders: orderClient(SERVICES.orders(), token),
    enrichment: enrichmentClient(SERVICES.enrichment(), token),
    payments: paymentClient(SERVICES.payments(), token),
  };
}

/** Dữ liệu bắt buộc của trang; service lỗi thì sang trang lỗi chung. */
export function need<T>({ data, response }: { data?: T; response: Response }): T {
  if (data === undefined) throw new Error(`${response.url} trả ${response.status}`);
  return data;
}

export async function getCategories(): Promise<CategoryNode[]> {
  return need(await catalogClient(SERVICES.catalog(), 300).GET("/v1/categories", { params: { query: { max_level: 2 } } })).items;
}
