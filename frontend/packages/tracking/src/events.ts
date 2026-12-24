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

export interface TrackEvents {
  "track.page.viewed.v1": { page: string; referrer: string | null };
  "track.product.viewed.v1": { product_id: string; source: ViewSource };
}

export type TrackEventName = keyof TrackEvents;

export const TRACK_EVENT_FIELDS: { [K in TrackEventName]: readonly (keyof TrackEvents[K])[] } = {
  "track.page.viewed.v1": ["page", "referrer"],
  "track.product.viewed.v1": ["product_id", "source"],
};
