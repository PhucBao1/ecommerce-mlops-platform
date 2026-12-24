"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

type Suggestion = { text: string; kind: "term" | "brand" | "product" };
const KIND: Record<Suggestion["kind"], string> = { term: "", brand: "Thương hiệu", product: "Sản phẩm" };

/** Ô tìm kiếm có gợi ý, theo mẫu combobox của WAI-ARIA: mũi tên để chọn, Esc để đóng. */
export function SearchBar() {
  const router = useRouter();
  const current = useSearchParams().get("q") ?? "";
  const [value, setValue] = useState(current);
  const [shownFor, setShownFor] = useState(current);
  const [items, setItems] = useState<Suggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = useRef(false);
  const listId = useId();

  // URL đổi (Back, bấm liên kết) → ô nhập theo URL
  if (shownFor !== current) {
    setShownFor(current);
    setValue(current);
  }

  useEffect(() => {
    if (!typed.current || value.trim().length < 2) return;
    const abort = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/suggest?q=${encodeURIComponent(value)}`, { signal: abort.signal });
        setItems(((await res.json()) as { items: Suggestion[] }).items);
        setActive(-1);
      } catch {
        // gõ tiếp nên hủy lượt cũ, hoặc mất mạng: không gợi ý
      }
    }, 150);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [value]);

  function go(query: string) {
    const q = query.trim();
    if (!q) return;
    typed.current = false;
    setValue(q);
    setItems([]);
    setOpen(false);
    router.push(`/search?q=${encodeURIComponent(q)}`);
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === "Escape") setOpen(false);
    if (items.length === 0 || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
    e.preventDefault();
    setOpen(true);
    const step = e.key === "ArrowDown" ? 1 : -1;
    const n = items.length + 1; // -1 = chưa chọn gợi ý nào, giữ câu đang gõ
    setActive((i) => ((i + 1 + step + n) % n) - 1);
  }

  const expanded = open && items.length > 0 && value.trim().length >= 2;
  return (
    <form
      role="search"
      className="relative w-full sm:max-w-xl"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        go(items[active]?.text ?? value);
      }}
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}
    >
      <label className="sr-only" htmlFor="site-search">Tìm sản phẩm</label>
      <input
        id="site-search"
        type="search"
        role="combobox"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        maxLength={200}
        placeholder="Tìm sản phẩm, ví dụ: tai nghe dưới $50"
        value={value}
        onChange={(e) => {
          typed.current = true;
          setValue(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        className="w-full rounded-ui border border-border bg-surface px-3 py-2 text-sm"
      />
      <ul
        id={listId}
        role="listbox"
        aria-label="Gợi ý"
        hidden={!expanded}
        className="absolute inset-x-0 top-full z-20 mt-1 overflow-hidden rounded-ui border border-border bg-bg py-1 shadow-lg"
      >
        {items.map((s, i) => (
          <li
            key={`${s.kind}:${s.text}`}
            id={`${listId}-${i}`}
            role="option"
            aria-selected={i === active}
            onMouseDown={(e) => {
              e.preventDefault(); // giữ focus ở ô nhập
              go(s.text);
            }}
            onMouseEnter={() => setActive(i)}
            className={`flex cursor-pointer items-baseline justify-between gap-3 px-3 py-1.5 text-sm ${i === active ? "bg-surface" : ""}`}
          >
            <span className="truncate">{s.text}</span>
            <span className="shrink-0 text-xs text-muted">{KIND[s.kind]}</span>
          </li>
        ))}
      </ul>
    </form>
  );
}
