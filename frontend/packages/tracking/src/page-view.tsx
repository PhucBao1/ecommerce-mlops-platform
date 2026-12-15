"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import { getTracker, stripUrl } from "./index";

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
