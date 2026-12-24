"use client";

import { useState } from "react";

import { problemText, send } from "@/lib/post";

import { MODES } from "./types";

/** Chọn mức tự chủ (US-2.1). Có hiệu lực ngay từ câu tiếp theo. */
export function ModeSettings({ mode, onChange }: { mode: number; onChange: (mode: number) => void }) {
  const [saving, setSaving] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function choose(next: number) {
    setSaving(next);
    setError(null);
    const result = await send<{ mode: number }>("PUT", "/api/agent/mode", { mode: next });
    setSaving(null);
    if (result.ok) onChange(result.data.mode);
    else setError(problemText(result.problem));
  }

  return (
    <fieldset disabled={saving !== null} className="border-b border-border bg-surface p-4 text-sm">
      <legend className="sr-only">Trợ lý được làm gì</legend>
      <p aria-hidden className="mb-2 font-semibold">Trợ lý được làm gì?</p>
      <div className="space-y-2">
        {MODES.map((m) => (
          <label key={m.mode} className="flex cursor-pointer gap-3 rounded-ui border border-border bg-bg p-3 has-checked:border-accent">
            <input type="radio" name="agent_mode" checked={(saving ?? mode) === m.mode} onChange={() => choose(m.mode)} className="mt-0.5 accent-accent" />
            <span><span className="font-medium">{m.name}</span><br /><span className="text-muted">{m.text}</span></span>
          </label>
        ))}
      </div>
      <p className="mt-2 text-xs text-muted">Đổi lại lúc nào cũng được. Hạ mức thì trợ lý mất quyền làm thay ngay.</p>
      <p role="alert" className="text-danger">{error}</p>
    </fieldset>
  );
}
