import { NextResponse } from "next/server";

import { withAuth } from "@ecom/auth";

import { APP } from "@/auth";
import { forgetGuest, getCart } from "@/lib/shop";

/** Gộp giỏ khách vào giỏ tài khoản rồi bỏ cookie giỏ khách (server component không xóa cookie được). */
export const POST = withAuth(APP, async () => {
  const cart = await getCart();
  return forgetGuest(NextResponse.json({ item_count: cart.item_count }));
});
