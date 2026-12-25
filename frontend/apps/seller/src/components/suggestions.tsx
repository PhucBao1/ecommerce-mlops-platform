"use client";

import { useEffect, useState } from "react";

import type { AttributeSuggestions } from "@ecom/api-client";
import { problemText, send } from "@ecom/api-client/browser";
import { buttonClass } from "@ecom/ui";

const EVERY_MS = 2000;
const GIVE_UP_MS = 40_000;

type Pair = { key: string; value: string };

/**
 * Gợi ý thuộc tính cho bản vừa lưu (US-3.1). Hỏi lại tới khi gợi ý theo kịp `version`.
 * Dùng gợi ý là đưa vào danh sách của form; chỉ được ghi khi người bán bấm lưu.
 */
export function Suggestions({ productId, version, attributes, onUse }: {
  productId: string; version: number; attributes: Pair[]; onUse: (pair: Pair) => void;
}) {
  const [data, setData] = useState<AttributeSuggestions | null>(null);
  const [waiting, setWaiting] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const started = Date.now();
    async function ask() {
      const result = await send<AttributeSuggestions>("GET", `/api/enrichment/products/${productId}/suggestions`);
      if (stopped) return;
      const current = result.ok && result.data.version >= version;
      if (current) setData(result.data);
      const done = current && result.data.status !== "waiting";
      if (done || Date.now() - started > GIVE_UP_MS) {
        setWaiting(false);
        return;
      }
      setWaiting(true);
      timer = setTimeout(ask, EVERY_MS);
    }
    void ask();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [productId, version]);

  async function reject(id: number) {
    const result = await send("POST", `/api/enrichment/suggestions/${id}:reject`, {});
    setError(result.ok ? null : problemText(result.problem));
    if (result.ok) setData((d) => d && { ...d, items: d.items.filter((s) => s.id !== id) });
  }

  if (data?.status === "unsupported") return null;
  const items = data?.items ?? [];
  const has = (key: string) => attributes.some((a) => a.key.toLowerCase() === key.toLowerCase());
  const blank = (data?.missing ?? []).filter((m) => m.required && !has(m.key) && !items.some((s) => s.key === m.key));
  const late = !waiting && (!data || data.status === "waiting" || data.status === "failed");
  if (!waiting && !late && !items.length && !blank.length) return null;

  return (
    <section aria-labelledby="suggestions" className="mt-2 rounded-ui border border-border bg-surface p-4 text-sm">
      <h3 id="suggestions" className="font-medium">Gợi ý thuộc tính</h3>
      <div role="status">
        {waiting ? <p className="mt-1 text-muted">Đang đọc tên và mô tả để tìm thuộc tính…</p> : null}
        {late ? <p className="mt-1 text-muted">Chưa lấy được gợi ý. Bạn cứ điền tay, hoặc mở lại trang này sau.</p> : null}
      </div>
      {items.length ? <p className="mt-1 text-muted">Bấm Dùng để đưa vào danh sách bên dưới. Bạn sửa được trước khi lưu.</p> : null}
      <ul className="divide-y divide-border">
        {items.map((s) => (
          <li key={s.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
            <div className="min-w-0 flex-1 basis-64">
              <p><span className="font-medium">{s.name_vi}:</span> {s.value_vi}</p>
              <p className="mt-0.5 text-muted">Trích từ nội dung: <q lang="en">{s.evidence}</q></p>
              <p className="mt-0.5 text-xs text-muted">
                Đề xuất bởi AI. {s.confidence === null ? "Chưa đủ dữ liệu để đo độ tin cậy." : `Độ tin cậy ${Math.round(s.confidence * 100)}%.`}
              </p>
            </div>
            {has(s.key) ? <span className="py-1.5 text-muted">Đã thêm, chờ lưu</span> : (
              <div className="flex gap-2">
                <button type="button" aria-label={`Dùng ${s.name_vi}: ${s.value_vi}`} className={buttonClass.secondary} onClick={() => onUse({ key: s.key, value: s.value })}>Dùng</button>
                <button type="button" aria-label={`Bỏ qua ${s.name_vi}: ${s.value_vi}`} className={buttonClass.ghost} onClick={() => void reject(s.id)}>Bỏ qua</button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {error ? <p role="alert" className="text-danger">{error}</p> : null}
      {!waiting && blank.length ? (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <span className="text-muted">Còn thiếu, nội dung chưa ghi:</span>
          {blank.map((m) => (
            <button key={m.key} type="button" className={buttonClass.secondary} onClick={() => onUse({ key: m.key, value: "" })}>Thêm {m.name_vi.toLowerCase()}</button>
          ))}
        </div>
      ) : null}
    </section>
  );
}
