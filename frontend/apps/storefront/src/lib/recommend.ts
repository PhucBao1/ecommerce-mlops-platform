import "server-only";

import { cookies } from "next/headers";

import { recommendationClient, type ProductSummary, type RecommendationRequest, type Recommendations } from "@ecom/api-client";
import { getAccessToken } from "@ecom/auth";

import { APP } from "@/auth";
import { getProducts } from "@/lib/catalog";
import { getMyProfile } from "@/lib/profile";
import { VISITOR_COOKIE } from "@/lib/visitor";

export type RecoInput = Partial<Omit<RecommendationRequest, "personalize">> & Pick<RecommendationRequest, "slot" | "top_k">;

export interface RecoItem {
  product: ProductSummary;
  reason: string;
}
export interface Reco {
  meta: Pick<Recommendations, "recommendation_id" | "slot" | "model_version" | "strategy">;
  items: RecoItem[];
}

/** Null khi service gợi ý hỏng: trang vẫn mở được, chỉ thiếu khối này. */
export async function getRecommendations(input: RecoInput): Promise<Reco | null> {
  try {
    const token = await getAccessToken(APP);
    // Chỉ trang chủ dùng lịch sử. Không đọc được lựa chọn của khách thì coi như đã tắt (DATA_PRIVACY)
    const personalize = input.slot !== "home.for_you" || !token || ((await getMyProfile())?.personalization ?? false);
    const jar = await cookies();
    const [sessionId, visitorId] = [jar.get("ecom_sid")?.value, jar.get(VISITOR_COOKIE)?.value];
    const { data } = await recommendationClient(process.env.RECOMMENDATION_URL ?? "http://recommendation:8000", token, sessionId, visitorId)
      .POST("/v1/recommendations", { body: { cart_product_ids: [], ...input, personalize }, signal: AbortSignal.timeout(2000) });
    if (!data) return null;
    const reasons = new Map(data.items.map((i) => [i.product_id, i.reason]));
    const products = await getProducts([...reasons.keys()]);
    return { meta: data, items: products.map((product) => ({ product, reason: reasons.get(product.id)! })) };
  } catch {
    return null;
  }
}
