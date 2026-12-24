"use client";

import { useState } from "react";

import { problemText, send } from "@/lib/post";

/** Đồng ý theo mục đích `agent_memory`; mặc định tắt (US-2.9 AC2). */
export function MemoryConsent({ granted }: { granted: boolean }) {
  const [checked, setChecked] = useState(granted);
  const [problem, setProblem] = useState<string | null>(null);

  async function change(next: boolean) {
    setChecked(next);
    const result = await send("PUT", "/api/me/consents", { agent_memory: next });
    setProblem(result.ok ? null : problemText(result.problem));
    if (!result.ok) setChecked(!next);
  }

  return (
    <section aria-labelledby="agent-memory" className="mt-10">
      <h2 id="agent-memory" className="text-lg font-semibold">Trợ lý mua sắm</h2>
      <label className="mt-3 flex gap-3 text-sm">
        <input type="checkbox" className="mt-0.5 size-4 accent-accent" checked={checked} onChange={(e) => change(e.target.checked)} />
        <span>
          <span className="font-medium">Giữ cuộc trò chuyện 30 ngày</span>
          <span className="block text-muted">Để bạn quay lại xem tiếp. Tắt thì cuộc trò chuyện bị xóa sau 24 giờ.</span>
        </span>
      </label>
      <p role="alert" className="mt-1 text-sm text-danger">{problem}</p>
    </section>
  );
}
