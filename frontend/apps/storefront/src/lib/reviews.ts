import "server-only";

import { reviewClient, type MyReview, type Review, type ReviewSummary } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";

export const reviews = (token: string | null) => reviewClient(process.env.REVIEW_URL ?? "http://review:8000", token);

export interface ReviewPage {
  summary: ReviewSummary;
  items: Review[];
  nextPageToken: string | null;
}

/** Null khi service review hỏng: trang sản phẩm vẫn mua được. */
export async function getReviews(productId: string, rating?: number, pageToken?: string): Promise<ReviewPage | null> {
  try {
    const path = { product_id: productId };
    const signal = AbortSignal.timeout(2000);
    const [summary, list] = await Promise.all([
      reviews(null).GET("/v1/products/{product_id}/reviews/summary", { params: { path }, signal }),
      reviews(null).GET("/v1/products/{product_id}/reviews", { params: { path, query: { rating, page_token: pageToken, page_size: 10 } }, signal }),
    ]);
    if (!summary.data) return null;
    // 400: page_token sửa tay trên URL → coi như trang trống
    return { summary: summary.data, items: list.data?.items ?? [], nextPageToken: list.data?.next_page_token ?? null };
  } catch {
    return null;
  }
}

/** Đánh giá của chính khách trong một đơn, theo sản phẩm. Null khi không đọc được. */
export async function getMyReviews(orderId: string): Promise<Map<string, MyReview> | null> {
  try {
    const token = await getAccessToken(APP);
    const { data } = await reviews(token).GET("/v1/reviews/mine", { params: { query: { order_id: orderId } } });
    return data ? new Map(data.items.map((r) => [r.product_id, r])) : null;
  } catch {
    return null;
  }
}
