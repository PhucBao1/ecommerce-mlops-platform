/**
 * Client TS sinh từ docs/reference/openapi/*.json (`pnpm gen:api`). Chỉ dùng phía
 * server (BFF): baseUrl là địa chỉ nội bộ của service, token lấy từ phiên.
 */
import createClient from "openapi-fetch";

import type { components as AgentComponents, paths as AgentPaths } from "./generated/agent-api";
import type { components as OrderComponents, paths as OrderPaths } from "./generated/cart-order";
import type { components as CatalogComponents, paths as CatalogPaths } from "./generated/catalog";
import type { components as EnrichmentComponents, paths as EnrichmentPaths } from "./generated/enrichment";
import type { components, paths as IdentityPaths } from "./generated/identity";
import type { components as NotificationComponents, paths as NotificationPaths } from "./generated/notification";
import type { components as PaymentComponents, paths as PaymentPaths } from "./generated/payment-sim";
import type { components as RecoComponents, paths as RecoPaths } from "./generated/recommendation";
import type { components as ReviewComponents, paths as ReviewPaths } from "./generated/review";
import type { components as SearchComponents, paths as SearchPaths } from "./generated/search";
import type { components as TrackingComponents, paths as TrackingPaths } from "./generated/tracking-ingest";

export type UserProfile = components["schemas"]["UserProfile"];
export type UserProfilePatch = components["schemas"]["UserProfilePatch"];

export type Address = components["schemas"]["AddressOut"];
export type AddressInput = components["schemas"]["AddressIn"];
export type Consents = components["schemas"]["Consents"];
export type MandateConstraints = components["schemas"]["Constraints"];

export function identityClient(baseUrl: string, accessToken: string) {
  return createClient<IdentityPaths>({
    baseUrl,
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
}

export type TrackBatch = TrackingComponents["schemas"]["TrackBatch"];
export type TrackResult = TrackingComponents["schemas"]["TrackResult"];

/** tracking-ingest nhận cả khách chưa đăng nhập: không có token thì không gửi Authorization. */
export function trackingClient(baseUrl: string, accessToken: string | null, visitorId?: string) {
  return createClient<TrackingPaths>({
    baseUrl,
    headers: {
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...(visitorId ? { "X-Visitor-Id": visitorId } : {}),
    },
    cache: "no-store",
  });
}

export type ProductSummary = CatalogComponents["schemas"]["ProductSummary"];
export type ProductDetail = CatalogComponents["schemas"]["ProductDetail"];
export type CategoryNode = CatalogComponents["schemas"]["CategoryNode"];

/** Catalog là dữ liệu công khai: không cần token, cache phía server `revalidate` giây. */
export function catalogClient(baseUrl: string, revalidate = 60) {
  return createClient<CatalogPaths>({
    baseUrl,
    fetch: (request: Request) => fetch(request, { next: { revalidate } } as RequestInit),
  });
}

export type SearchResponse = SearchComponents["schemas"]["SearchResponse"];
export type SearchItem = SearchComponents["schemas"]["SearchItem"];

/** Tìm kiếm công khai. `sessionId` để nối event với hành vi trong phiên, `visitorId` để chia nhóm thí nghiệm. */
export function searchClient(baseUrl: string, sessionId?: string, visitorId?: string) {
  return createClient<SearchPaths>({
    baseUrl,
    headers: {
      ...(sessionId ? { "X-Session-Id": sessionId } : {}),
      ...(visitorId ? { "X-Visitor-Id": visitorId } : {}),
    },
    cache: "no-store",
  });
}

type OrderSchemas = OrderComponents["schemas"];
export type Cart = OrderSchemas["CartOut"];
export type CartLine = OrderSchemas["CartLine"];
export type CheckoutRequest = OrderSchemas["CheckoutRequest"];
export type OrderDetail = OrderSchemas["OrderDetail"];
export type OrderSummary = OrderSchemas["OrderSummary"];
export type OrderStatus = OrderDetail["status"];
export type StockLevel = OrderSchemas["StockLevel"];

/** Lỗi problem+json của mọi service (API_GUIDELINES mục 4). */
export interface Problem {
  code: string;
  detail?: string;
  errors?: { field: string; code: string; [key: string]: unknown }[];
}

/**
 * `accessToken`: token của khách, hoặc token service account của BFF kèm `anonymousId` (giỏ khách
 * chưa đăng nhập). Null chỉ dùng được cho `/v1/stock`.
 */
export function orderClient(baseUrl: string, accessToken: string | null, anonymousId?: string) {
  return createClient<OrderPaths>({
    baseUrl,
    headers: {
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...(anonymousId ? { "X-Anonymous-Id": anonymousId } : {}),
    },
    cache: "no-store",
  });
}

type ReviewSchemas = ReviewComponents["schemas"];
export type Review = ReviewSchemas["ReviewOut"];
export type MyReview = ReviewSchemas["MyReview"];
export type ReviewSummary = ReviewSchemas["ReviewSummary"];
export type ReviewCreate = ReviewSchemas["ReviewCreate"];

/** Đọc review là công khai; viết và xem review của mình cần token của khách. */
export function reviewClient(baseUrl: string, accessToken: string | null) {
  return createClient<ReviewPaths>({
    baseUrl,
    headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    cache: "no-store",
  });
}

export type RecommendationRequest = RecoComponents["schemas"]["RecommendationRequest"];
export type Recommendations = RecoComponents["schemas"]["Recommendations"];

/** Khách chưa đăng nhập: gợi ý theo hành vi của `sessionId`. */
export function recommendationClient(baseUrl: string, accessToken: string | null, sessionId?: string, visitorId?: string) {
  return createClient<RecoPaths>({
    baseUrl,
    headers: {
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...(sessionId ? { "X-Session-Id": sessionId } : {}),
      ...(visitorId ? { "X-Visitor-Id": visitorId } : {}),
    },
    cache: "no-store",
  });
}

export type NotificationItem = NotificationComponents["schemas"]["NotificationOut"];
export type NotificationPreference = NotificationComponents["schemas"]["PreferenceItem"];

export function notificationClient(baseUrl: string, accessToken: string) {
  return createClient<NotificationPaths>({ baseUrl, headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store" });
}

export type Conversation = AgentComponents["schemas"]["ConversationDetail"];

/** Các endpoint trả JSON của agent; stream thì BFF chuyển nguyên phản hồi. */
export function agentClient(baseUrl: string, accessToken: string) {
  return createClient<AgentPaths>({ baseUrl, headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store" });
}

type CatalogSchemas = CatalogComponents["schemas"];
export type SellerProduct = CatalogSchemas["SellerProduct"];
export type SellerProductDetail = CatalogSchemas["SellerProductDetail"];
export type ProductChange = CatalogSchemas["ChangeOut"];
export type SellerOrder = OrderSchemas["SellerOrder"];
export type SellerStock = OrderSchemas["SellerStock"];
export type SellerSales = OrderSchemas["Sales"];
export type SellerBalance = PaymentComponents["schemas"]["Balance"];

/** API `/v1/seller/*`: shop lấy từ token, không cache. */
export function sellerCatalogClient(baseUrl: string, accessToken: string) {
  return createClient<CatalogPaths>({ baseUrl, headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store" });
}

export function paymentClient(baseUrl: string, accessToken: string) {
  return createClient<PaymentPaths>({ baseUrl, headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store" });
}

export type AttributeSuggestions = EnrichmentComponents["schemas"]["SuggestionList"];

export function enrichmentClient(baseUrl: string, accessToken: string) {
  return createClient<EnrichmentPaths>({ baseUrl, headers: { Authorization: `Bearer ${accessToken}` }, cache: "no-store" });
}

export type CheckoutPreview = OrderSchemas["CheckoutPreview"];
export type ReturnRequest = OrderSchemas["ReturnOut"];
export type Coupon = OrderSchemas["CouponOut"];
