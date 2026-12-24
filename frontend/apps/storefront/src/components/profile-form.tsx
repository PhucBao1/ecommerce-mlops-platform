"use client";

import { useState, type FormEvent } from "react";

import type { UserProfile, UserProfilePatch } from "@ecom/api-client";
import { buttonClass } from "@ecom/ui";

type Status = { kind: "idle" } | { kind: "saving" } | { kind: "saved" } | { kind: "error"; message: string };

/** Sửa phần hồ sơ identity giữ (PATCH /api/me → BFF → identity). */
export function ProfileForm({ initial }: { initial: UserProfile }) {
  const [displayName, setDisplayName] = useState(initial.display_name ?? "");
  const [phone, setPhone] = useState(initial.phone ?? "");
  const [locale, setLocale] = useState<"vi" | "en">(initial.locale === "en" ? "en" : "vi");
  const [personalization, setPersonalization] = useState(initial.personalization);
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setStatus({ kind: "saving" });
    const body: UserProfilePatch = {
      display_name: displayName.trim() || null,
      phone: phone.trim() || null,
      locale,
      personalization,
    };
    const res = await fetch("/api/me", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.ok) setStatus({ kind: "saved" });
    else if (res.status === 422) setStatus({ kind: "error", message: "Giá trị chưa hợp lệ (SĐT 8–15 chữ số)." });
    else setStatus({ kind: "error", message: "Lưu không được, thử lại sau." });
  }

  const field = "mt-1 w-full rounded-ui border border-border bg-surface px-3 py-1.5 text-sm";
  return (
    <form onSubmit={submit} className="mt-8 space-y-4">
      <div>
        <label htmlFor="display_name" className="text-sm font-medium">
          Tên hiển thị
        </label>
        <input id="display_name" className={field} maxLength={100} value={displayName}
          onChange={(e) => setDisplayName(e.target.value)} />
      </div>
      <div>
        <label htmlFor="phone" className="text-sm font-medium">
          Số điện thoại
        </label>
        <input id="phone" className={field} inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
      </div>
      <div>
        <label htmlFor="locale" className="text-sm font-medium">
          Ngôn ngữ
        </label>
        <select id="locale" className={field} value={locale} onChange={(e) => setLocale(e.target.value as "vi" | "en")}>
          <option value="vi">Tiếng Việt</option>
          <option value="en">English</option>
        </select>
      </div>
      <label className="flex gap-3 text-sm">
        <input type="checkbox" className="mt-0.5 size-4 accent-accent" checked={personalization} onChange={(e) => setPersonalization(e.target.checked)} />
        <span>
          <span className="font-medium">Gợi ý theo sở thích</span>
          <span className="block text-muted">Dựa trên sản phẩm bạn đã xem và mua. Tắt thì trang chủ hiện hàng đang được mua nhiều.</span>
        </span>
      </label>
      <div className="flex items-center gap-3">
        <button type="submit" className={buttonClass.primary} disabled={status.kind === "saving"}>
          {status.kind === "saving" ? "Đang lưu…" : "Lưu"}
        </button>
        <span role="status" className="text-sm">
          {status.kind === "saved" ? <span className="text-success">Đã lưu</span> : null}
          {status.kind === "error" ? <span className="text-danger">{status.message}</span> : null}
        </span>
      </div>
    </form>
  );
}
