import "server-only";

import { randomBytes } from "node:crypto";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { orderClient, type Cart, type OrderDetail, type OrderSummary, type ReturnRequest, type StockLevel } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";
import { serviceToken } from "@/lib/service-token";

const baseUrl = () => process.env.CART_ORDER_URL ?? "http://cart-order:8000";
/** Mã giỏ của khách chưa đăng nhập: ai có mã là có giỏ, nên cookie httpOnly và mã ngẫu nhiên 128 bit. */
const GUEST_COOKIE = "ecom_aid";
const GUEST_ID = /^[0-9a-f]{32}$/;
const EMPTY: Cart = { items: [], item_count: 0, total_cents: 0, currency: "USD" };

export async function guestId(): Promise<string | undefined> {
  const value = (await cookies()).get(GUEST_COOKIE)?.value;
  return value && GUEST_ID.test(value) ? value : undefined;
}

export const userClient = (token: string) => orderClient(baseUrl(), token);

/**
 * Giỏ hiện tại. Vừa đăng nhập mà còn giỏ khách thì gộp luôn (US-1.6): cart-order xóa giỏ khách trong
 * cùng transaction, nên gọi lại nhiều lần không cộng dồn.
 */
export async function getCart(): Promise<Cart> {
  const [token, guest] = await Promise.all([getAccessToken(APP), guestId()]);
  if (!token && !guest) return EMPTY;
  const { data, response } =
    token && guest
      ? await orderClient(baseUrl(), token, guest).POST("/v1/carts/me:merge")
      : await orderClient(baseUrl(), token ?? (await serviceToken()), token ? undefined : guest).GET("/v1/carts/me");
  if (!data) throw new Error(`cart-order trả ${response.status}`);
  return data;
}

/** Số trên biểu tượng giỏ: giỏ hỏng thì trang vẫn phải mở được. */
export async function getCartCount(): Promise<number> {
  try {
    return (await getCart()).item_count;
  } catch {
    return 0;
  }
}

/** Client cho route handler ghi giỏ; khách mới thì cấp mã và đặt cookie vào phản hồi qua `respond`. */
export async function cartWriter(token: string | null) {
  const existing = await guestId();
  const guest = token ? undefined : (existing ?? randomBytes(16).toString("hex"));
  return {
    client: orderClient(baseUrl(), token ?? (await serviceToken()), guest),
    respond(body: unknown, status: number) {
      const res = NextResponse.json(body, { status });
      if (guest) {
        res.cookies.set(GUEST_COOKIE, guest, {
          httpOnly: true, sameSite: "lax", path: "/", maxAge: 30 * 24 * 3600,
          secure: (process.env.NEXTAUTH_URL ?? "").startsWith("https://"),
        });
      }
      return res;
    },
  };
}

export function forgetGuest(res: NextResponse): NextResponse {
  res.cookies.set(GUEST_COOKIE, "", { path: "/", maxAge: 0 });
  return res;
}

/** Tồn kho công khai. Null khi cart-order không trả lời: trang sản phẩm vẫn hiện, chỉ khóa nút mua. */
export async function getStock(variantId: string): Promise<StockLevel | null> {
  try {
    const { data } = await orderClient(baseUrl(), null).GET("/v1/stock", { params: { query: { variant_ids: variantId } } });
    return data?.items[0] ?? null;
  } catch {
    return null;
  }
}

async function requireClient() {
  const token = await getAccessToken(APP);
  if (!token) throw new Error("Phiên đăng nhập đã hết hạn");
  return userClient(token);
}

export async function getOrder(id: string): Promise<OrderDetail | null> {
  const client = await requireClient();
  const { data, response } = await client.GET("/v1/orders/{order_id}", { params: { path: { order_id: id } } });
  if (response.status === 404) return null;
  if (!data) throw new Error(`cart-order trả ${response.status}`);
  return data;
}

export async function getOrders(pageToken?: string): Promise<{ items: OrderSummary[]; nextPageToken: string | null }> {
  const client = await requireClient();
  const { data, response } = await client.GET("/v1/orders", { params: { query: { page_size: 10, page_token: pageToken } } });
  if (response.status === 400) return { items: [], nextPageToken: null };
  if (!data) throw new Error(`cart-order trả ${response.status}`);
  return { items: data.items, nextPageToken: data.next_page_token ?? null };
}

export async function getReturns(orderId: string): Promise<ReturnRequest[]> {
  const client = await requireClient();
  const { data, response } = await client.GET("/v1/returns", { params: { query: { order_id: orderId, page_size: 100 } } });
  if (!data) throw new Error(`cart-order trả ${response.status}`);
  return data.items;
}
