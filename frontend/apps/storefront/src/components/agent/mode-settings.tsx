"use client";

import { useState } from "react";

import { LimitForm } from "./purchase-limit";
import { MODES, type LimitOptions } from "./types";

interface Props {
  mode: number;
  options: LimitOptions | null;
  /** Trả câu báo lỗi, hoặc null nếu đã đổi xong */
  onChange: (mode: number) => Promise<string | null>;
  onLimitSaved: () => void;
}

/** Chọn mức tự chủ (US-2.1). Có hiệu lực ngay từ câu tiếp theo; riêng mức 4 chỉ bật khi khách đặt xong hạn mức. */
export function ModeSettings({ mode, options, onChange, onLimitSaved }: Props) {
  const [saving, setSaving] = useState<number | null>(null);
  const [drafting, setDrafting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function choose(next: number) {
    setDrafting(next === 4);
    setError(null);
    if (next === 4) return;
    setSaving(next);
    setError(await onChange(next));
    setSaving(null);
  }

  const chosen = drafting ? 4 : (saving ?? mode);
  return (
    <div className="max-h-[70%] shrink-0 overflow-y-auto border-b border-border bg-surface p-4 text-sm">
      <fieldset disabled={saving !== null}>
        <legend className="mb-2 font-semibold">Trợ lý được làm gì?</legend>
        <div className="space-y-2">
          {MODES.map((m) => (
            <label key={m.mode} className="flex cursor-pointer gap-3 rounded-ui border border-border bg-bg p-3 has-checked:border-accent">
              <input type="radio" name="agent_mode" checked={chosen === m.mode} onChange={() => choose(m.mode)} className="mt-0.5 accent-accent" />
              <span><span className="font-medium">{m.name}</span><br /><span className="text-muted">{m.text}</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      {chosen === 4 ? (options ? <LimitForm options={options} onSaved={onLimitSaved} /> : <p className="mt-3 text-muted">Đang tải…</p>) : null}
      <p className="mt-2 text-xs text-muted">Đổi lại lúc nào cũng được. Hạ mức thì trợ lý mất quyền làm thay ngay.</p>
      <p role="alert" className="text-danger">{error}</p>
    </div>
  );
}
