"use client";

import { useState } from "react";

import type { NotificationPreference } from "@ecom/api-client";

import { problemText, send } from "@/lib/post";

const NAMES: Record<string, string> = {
  ACTION_PENDING: "Trợ lý đang chờ bạn duyệt",
  ORDER_CONFIRMED: "Đơn hàng được xác nhận",
  ORDER_CANCELLED: "Đơn hàng bị hủy",
  ORDER_REJECTED: "Không đặt được đơn hàng",
  ORDER_SHIPPED: "Đơn hàng đang giao",
  ORDER_DELIVERED: "Đơn hàng đã giao",
  RETURN_APPROVED: "Yêu cầu trả hàng được chấp nhận",
  RETURN_REJECTED: "Yêu cầu trả hàng bị từ chối",
  RETURN_REFUNDED: "Đã hoàn tiền trả hàng",
};
const CHANNELS = { app: "trên trang", email: "qua email" };

/** Danh sách do server đưa: loại không tắt được thì không có ở đây (US-2.7 AC3). */
export function NotificationSettings({ initial }: { initial: NotificationPreference[] }) {
  const [items, setItems] = useState(initial);
  const [problem, setProblem] = useState<string | null>(null);

  async function change(item: NotificationPreference, enabled: boolean) {
    const apply = (value: boolean) => setItems((all) => all.map((i) => (i.type === item.type && i.channel === item.channel ? { ...i, enabled: value } : i)));
    apply(enabled);
    const result = await send("PUT", "/api/notifications/preferences", { ...item, enabled });
    setProblem(result.ok ? null : problemText(result.problem));
    if (!result.ok) apply(!enabled);
  }

  return (
    <section aria-labelledby="notification-settings" className="mt-10">
      <h2 id="notification-settings" className="text-lg font-semibold">Thông báo</h2>
      <p className="mt-1 text-sm text-muted">Khi trợ lý đặt đơn thay bạn, chúng tôi luôn báo cả trên trang và qua email.</p>
      <ul className="mt-3 space-y-2 text-sm">
        {items.map((i) => (
          <li key={`${i.type}-${i.channel}`}>
            <label className="flex gap-3">
              <input type="checkbox" className="mt-0.5 size-4 accent-accent" checked={i.enabled} onChange={(e) => change(i, e.target.checked)} />
              {NAMES[i.type] ?? i.type} ({CHANNELS[i.channel]})
            </label>
          </li>
        ))}
      </ul>
      <p role="alert" className="mt-1 text-sm text-danger">{problem}</p>
    </section>
  );
}
