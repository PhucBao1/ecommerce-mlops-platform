import type { TrackEventName, TrackEvents } from "./events";
import { sessionId } from "./session";

export { TRACK_EVENT_FIELDS, viewSource, type RecoSlot, type TrackEventName, type TrackEvents, type ViewSource } from "./events";
export { sessionId } from "./session";

export interface QueuedEvent {
  event: TrackEventName;
  occurred_at: string;
  properties: TrackEvents[TrackEventName];
}

export interface TrackerOptions {
  /** Route handler cùng origin; BFF chuyển tiếp tới tracking-ingest. */
  endpoint?: string;
  /** Gửi khi đủ số event này (server nhận tối đa 50). */
  maxBatch?: number;
  /** Hoặc sau chừng này ms kể từ event đầu tiên trong hàng đợi. */
  flushMs?: number;
  session?: () => string;
  send?: (body: string, beacon: boolean) => void;
}

export interface Tracker {
  track<K extends TrackEventName>(event: K, properties: TrackEvents[K]): void;
  /** `beacon`: trang sắp đóng → dùng `navigator.sendBeacon` để không mất lô cuối. */
  flush(beacon?: boolean): void;
}

function defaultSend(endpoint: string) {
  return (body: string, beacon: boolean) => {
    if (beacon && typeof navigator !== "undefined" && navigator.sendBeacon?.(endpoint, new Blob([body], { type: "application/json" }))) {
      return;
    }
    // Tracking không được làm hỏng trang: lỗi mạng thì bỏ lô
    fetch(endpoint, { method: "POST", body, headers: { "Content-Type": "application/json" }, keepalive: true }).catch(() => {});
  };
}

export function createTracker(opts: TrackerOptions = {}): Tracker {
  const endpoint = opts.endpoint ?? "/api/track";
  const maxBatch = opts.maxBatch ?? 20;
  const flushMs = opts.flushMs ?? 5000;
  const session = opts.session ?? (() => sessionId());
  const send = opts.send ?? defaultSend(endpoint);
  let queue: QueuedEvent[] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;

  const tracker: Tracker = {
    track(event, properties) {
      queue.push({ event, occurred_at: new Date().toISOString(), properties });
      if (queue.length >= maxBatch) tracker.flush();
      else timer ??= setTimeout(() => tracker.flush(), flushMs);
    },
    flush(beacon = false) {
      clearTimeout(timer);
      timer = undefined;
      if (queue.length === 0) return;
      const events = queue;
      queue = [];
      send(JSON.stringify({ session_id: session(), events }), beacon);
    },
  };
  return tracker;
}

let browserTracker: Tracker | undefined;

/** Tracker dùng chung trong trình duyệt; gửi nốt hàng đợi khi tab ẩn hoặc trang đóng. */
export function getTracker(): Tracker {
  if (!browserTracker) {
    const tracker = createTracker();
    addEventListener("visibilitychange", () => document.visibilityState === "hidden" && tracker.flush(true));
    addEventListener("pagehide", () => tracker.flush(true));
    browserTracker = tracker;
  }
  return browserTracker;
}

/** Bỏ query/hash (có thể chứa PII, TRACKING_PLAN) — chỉ giữ origin + đường dẫn. */
export function stripUrl(url: string): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return `${u.origin}${u.pathname}`;
  } catch {
    return null;
  }
}
