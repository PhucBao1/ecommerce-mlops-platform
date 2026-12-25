"use client";

import { buttonClass } from "@ecom/ui";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto max-w-xl px-4 py-16">
      <h1 className="text-2xl font-semibold">Trang này đang gặp lỗi</h1>
      <p className="mt-3 text-muted">Hệ thống chưa phản hồi. Bạn thử lại sau ít phút.</p>
      <button type="button" onClick={reset} className={`mt-6 ${buttonClass.primary}`}>Thử lại</button>
    </main>
  );
}
