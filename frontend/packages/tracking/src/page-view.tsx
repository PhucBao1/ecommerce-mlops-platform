"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import { getTracker, stripUrl, type TrackEventName, type TrackEvents } from "./index";

/** Gửi `track.page.viewed.v1` mỗi lần đổi trang (kể cả điều hướng phía client). Đặt một lần trong layout. */
export function PageViewTracker() {
  const pathname = usePathname();
  const previous = useRef<string | null>(null);

  useEffect(() => {
    // Lần đầu: referrer của trình duyệt; sau đó: trang trước trong app
    const referrer = previous.current ? `${location.origin}${previous.current}` : stripUrl(document.referrer);
    getTracker().track("track.page.viewed.v1", { page: pathname, referrer });
    previous.current = pathname;
  }, [pathname]);

  return null;
}

/** Gửi một event khi thành phần xuất hiện; gửi lại nếu nội dung event đổi. Dùng từ server component. */
export function TrackOnMount<K extends TrackEventName>({ event, properties }: { event: K; properties: TrackEvents[K] }) {
  const body = JSON.stringify(properties);
  const sent = useRef<string | null>(null);

  useEffect(() => {
    if (sent.current === body) return; // Strict Mode chạy effect hai lần
    sent.current = body;
    getTracker().track(event, JSON.parse(body) as TrackEvents[K]);
  }, [event, body]);

  return null;
}
