"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import type { CategoryNode, SellerProductDetail } from "@ecom/api-client";
import { buttonClass } from "@ecom/ui";

import { parseUsd } from "@/lib/labels";
import { useSend } from "@/lib/use-send";

import { inputClass } from "./parts";
import { Suggestions } from "./suggestions";

const lines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const FIELD_ERROR: Record<string, string> = { images: "Ảnh phải là link https trên m.media-amazon.com, mỗi dòng một link." };

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      <div className="mt-1">{children}</div>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </div>
  );
}

/** Đường dẫn "Điện tử › Tai nghe" cho từng danh mục. */
function categoryOptions(categories: CategoryNode[]) {
  const byId = new Map(categories.map((c) => [c.id, c]));
  const path = (c: CategoryNode): string => {
    const parent = c.parent_id ? byId.get(c.parent_id) : undefined;
    return `${parent ? `${path(parent)} › ` : ""}${c.name_vi ?? c.name}`;
  };
  return categories.map((c) => ({ id: c.id, label: path(c) })).sort((a, b) => a.label.localeCompare(b.label, "vi"));
}

export function ProductForm({ categories, product }: { categories: CategoryNode[]; product?: SellerProductDetail }) {
  const router = useRouter();
  const { busy, problem, error, run } = useSend();
  const [saved, setSaved] = useState(false);
  const [attributes, setAttributes] = useState(product?.attributes.map(({ key, value }) => ({ key, value })) ?? []);
  const options = categoryOptions(categories);

  async function submit(form: FormData) {
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const body = {
      title: text("title"), category_id: text("category"), brand: text("brand") || null, description: text("description"),
      features: lines(text("features")), images: lines(text("images")), attributes: attributes.filter((a) => a.key.trim() && a.value.trim()),
    };
    if (product) {
      setSaved(!!(await run("PATCH", `/api/catalog/products/${product.id}`, { ...body, revision: product.revision })));
      return;
    }
    const created = await run<SellerProductDetail>("POST", "/api/catalog/products", { ...body, price_cents: parseUsd(text("price")) });
    if (created) router.push(`/products/${created.id}`);
  }

  const set = (i: number, patch: Partial<{ key: string; value: string }>) =>
    setAttributes((all) => all.map((a, j) => (i === j ? { ...a, ...patch } : a)));
  const field = problem?.errors?.[0]?.field?.split(/[.[]/)[0] ?? "";

  return (
    <form className="mt-6 max-w-2xl space-y-5" onSubmit={(e) => { e.preventDefault(); void submit(new FormData(e.currentTarget)); }}>
      <Field id="title" label="Tên sản phẩm"><input id="title" name="title" required maxLength={500} defaultValue={product?.title} className={inputClass} /></Field>
      <Field id="category" label="Danh mục">
        <select id="category" name="category" required defaultValue={product?.category_id ?? ""} className={inputClass}>
          <option value="" disabled>Chọn danh mục</option>
          {product && !options.some((o) => o.id === product.category_id) ? <option value={product.category_id}>Giữ danh mục hiện tại</option> : null}
          {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
      </Field>
      {product ? null : (
        <Field id="price" label="Giá bán (USD)">
          <input id="price" name="price" required inputMode="decimal" pattern="\s*\d{1,6}([.,]\d{1,2})?\s*" title="Ví dụ 19.99" className={`${inputClass} max-w-36`} />
        </Field>
      )}
      <Field id="brand" label="Thương hiệu"><input id="brand" name="brand" maxLength={300} defaultValue={product?.brand ?? ""} className={inputClass} /></Field>
      <Field id="features" label="Điểm nổi bật" hint="Mỗi dòng một ý.">
        <textarea id="features" name="features" rows={5} defaultValue={product?.features.join("\n")} className={inputClass} />
      </Field>
      <Field id="description" label="Mô tả">
        <textarea id="description" name="description" rows={5} maxLength={10000} defaultValue={product?.description} className={inputClass} />
      </Field>
      <Field id="images" label="Ảnh" hint="Mỗi dòng một link. Ảnh đầu tiên là ảnh đại diện.">
        <textarea id="images" name="images" rows={3} defaultValue={product?.images.join("\n")} className={inputClass} />
      </Field>
      <fieldset id="attributes">
        <legend className="text-sm font-medium">Thuộc tính</legend>
        {product ? (
          <Suggestions productId={product.id} version={product.version} attributes={attributes}
            onUse={(pair) => setAttributes((all) => [...all, pair])} />
        ) : <p className="mt-1 text-xs text-muted">Lưu bản nháp xong sẽ có gợi ý thuộc tính lấy từ tên và mô tả.</p>}
        <ul className="mt-1 space-y-2">
          {attributes.map((a, i) => (
            <li key={i} className="flex gap-2">
              <input aria-label={`Tên thuộc tính ${i + 1}`} value={a.key} maxLength={200} onChange={(e) => set(i, { key: e.target.value })} className={inputClass} />
              <input aria-label={`Giá trị thuộc tính ${i + 1}`} value={a.value} maxLength={4000} onChange={(e) => set(i, { value: e.target.value })} className={inputClass} />
              <button type="button" aria-label={`Xóa thuộc tính ${i + 1}`} className={buttonClass.ghost} onClick={() => setAttributes((all) => all.filter((_, j) => j !== i))}>Xóa</button>
            </li>
          ))}
        </ul>
        {attributes.length < 50 ? (
          <button type="button" className={`mt-2 ${buttonClass.secondary}`} onClick={() => setAttributes((all) => [...all, { key: "", value: "" }])}>Thêm thuộc tính</button>
        ) : null}
      </fieldset>
      <div className="flex items-center gap-3">
        <button disabled={busy} className={buttonClass.primary}>{busy ? "Đang lưu…" : product ? "Lưu thay đổi" : "Lưu bản nháp"}</button>
        {saved && !error ? <span role="status" className="text-sm text-success">Đã lưu.</span> : null}
        {error ? <span role="alert" className="text-sm text-danger">{FIELD_ERROR[field] ?? error}</span> : null}
      </div>
    </form>
  );
}
