/**
 * Event client theo TRACKING_PLAN — chỉ những event đã có schema Avro ở
 * `packages/ecom_events/src/ecom_events/schemas/track/`. Thêm event: TRACKING_PLAN → schema → đây
 * (test so khớp tên và trường với file .avsc). Sai tên event là lỗi biên dịch.
 */
export const VIEW_SOURCES = ["search", "reco", "browse", "agent", "direct"] as const;
export type ViewSource = (typeof VIEW_SOURCES)[number];

/** `?source=` trên URL là dữ liệu người dùng sửa được → giá trị lạ coi như vào thẳng. */
export function viewSource(raw: unknown): ViewSource {
  return VIEW_SOURCES.find((s) => s === raw) ?? "direct";
}

export type RecoSlot = "home.for_you" | "pdp.similar" | "cart.complements";

export interface TrackEvents {
  "track.page.viewed.v1": { page: string; referrer: string | null };
  "track.product.viewed.v1": { product_id: string; source: ViewSource };
  "track.search.submitted.v1": { search_request_id: string; ranker_version: string; result_count: number; filters: string[] };
  "track.search_result.clicked.v1": { search_request_id: string; product_id: string; position: number };
  "track.cart_item.added.v1": { variant_id: string; quantity: number; source: ViewSource };
  "track.cart_item.removed.v1": { variant_id: string; quantity: number };
  "track.checkout.started.v1": { cart_value_cents: number; item_count: number };
  "track.recommendation.impressed.v1": { recommendation_id: string; slot: RecoSlot; model_version: string; product_ids: string[] };
  "track.recommendation.clicked.v1": { recommendation_id: string; product_id: string; position: number };
}

export type TrackEventName = keyof TrackEvents;

export const TRACK_EVENT_FIELDS: { [K in TrackEventName]: readonly (keyof TrackEvents[K])[] } = {
  "track.page.viewed.v1": ["page", "referrer"],
  "track.product.viewed.v1": ["product_id", "source"],
  "track.search.submitted.v1": ["search_request_id", "ranker_version", "result_count", "filters"],
  "track.search_result.clicked.v1": ["search_request_id", "product_id", "position"],
  "track.cart_item.added.v1": ["variant_id", "quantity", "source"],
  "track.cart_item.removed.v1": ["variant_id", "quantity"],
  "track.checkout.started.v1": ["cart_value_cents", "item_count"],
  "track.recommendation.impressed.v1": ["recommendation_id", "slot", "model_version", "product_ids"],
  "track.recommendation.clicked.v1": ["recommendation_id", "product_id", "position"],
};
