"use client";

import { useEffect } from "react";

/** Chỉ hiện ngay sau đăng nhập khi còn cookie giỏ khách: gộp xong thì server xóa cookie. */
export function MergeGuestCart() {
  useEffect(() => {
    void fetch("/api/cart/merge", { method: "POST" }).catch(() => {});
  }, []);
  return null;
}
