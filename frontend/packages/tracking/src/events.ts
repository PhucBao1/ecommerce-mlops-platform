/**
 * Event client theo TRACKING_PLAN — chỉ những event đã có schema Avro ở
 * `packages/ecom_events/src/ecom_events/schemas/track/`. Thêm event: TRACKING_PLAN → schema → đây
 * (test so khớp tên và trường với file .avsc). Sai tên event là lỗi biên dịch.
 */
export interface TrackEvents {
  "track.page.viewed.v1": { page: string; referrer: string | null };
}

export type TrackEventName = keyof TrackEvents;

export const TRACK_EVENT_FIELDS: { [K in TrackEventName]: readonly (keyof TrackEvents[K])[] } = {
  "track.page.viewed.v1": ["page", "referrer"],
};
