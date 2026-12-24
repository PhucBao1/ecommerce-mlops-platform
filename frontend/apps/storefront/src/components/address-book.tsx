"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import type { Address, AddressInput } from "@ecom/api-client";
import { buttonClass } from "@ecom/ui";

import { ADDRESS_FIELDS, addressErrors, normalizePhone, type AddressErrors, type AddressField } from "@/lib/address";
import { problemText, send } from "@/lib/post";

const EMPTY = { label: "", full_name: "", phone: "", line: "", province: "" };

/** Sổ địa chỉ. Trợ lý chỉ biết tên gọi ("Nhà"), không thấy địa chỉ hay số điện thoại. */
export function AddressBook({ addresses }: { addresses: Address[] }) {
  const router = useRouter();
  const [form, setForm] = useState<typeof EMPTY | null>(null);
  const [errors, setErrors] = useState<AddressErrors & { label?: string }>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(method: string, body: unknown): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    const result = await send(method, "/api/me/addresses", body);
    setBusy(false);
    if (!result.ok) setProblem(problemText(result.problem));
    router.refresh();
    return result.ok;
  }

  async function add(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    const found = { ...addressErrors(form), ...(form.label.trim() ? {} : { label: "Đặt tên cho địa chỉ, ví dụ Nhà" }) };
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    const body: AddressInput = { ...form, phone: normalizePhone(form.phone), is_default: addresses.length === 0 };
    if (await run("POST", body)) setForm(null);
  }

  const fields: { name: AddressField | "label"; label: string; autoComplete?: string; inputMode?: "tel" }[] = [
    { name: "label", label: "Tên gọi (Nhà, Công ty…)" }, ...ADDRESS_FIELDS];
  return (
    <section aria-labelledby="addresses" className="mt-10">
      <h2 id="addresses" className="text-lg font-semibold">Sổ địa chỉ</h2>
      <ul className="mt-3 divide-y divide-border text-sm">
        {addresses.map((a) => (
          <li key={a.id} className="flex flex-wrap justify-between gap-3 py-3">
            <div>
              <p className="font-medium">{a.label}{a.is_default ? <span className="ml-2 text-xs font-normal text-success">Mặc định</span> : null}</p>
              <p className="text-muted">{a.full_name}, {a.phone}<br />{a.line}, {a.province}</p>
            </div>
            <div className="flex items-start gap-1">
              {a.is_default ? null : <button type="button" disabled={busy} className={buttonClass.ghost} onClick={() => run("PATCH", { id: a.id })}>Đặt mặc định</button>}
              <button type="button" disabled={busy} className={buttonClass.ghost} onClick={() => run("DELETE", { id: a.id })}>Xóa<span className="sr-only"> {a.label}</span></button>
            </div>
          </li>
        ))}
      </ul>
      {form ? (
        <form onSubmit={add} noValidate className="mt-3 space-y-3 rounded-ui bg-surface p-4">
          {fields.map((f) => (
            <div key={f.name}>
              <label htmlFor={`adr-${f.name}`} className="text-sm font-medium">{f.label}</label>
              <input id={`adr-${f.name}`} autoComplete={f.autoComplete} inputMode={f.inputMode} maxLength={f.name === "label" ? 30 : 200} value={form[f.name]}
                onChange={(e) => setForm({ ...form, [f.name]: e.target.value })} aria-invalid={!!errors[f.name]}
                aria-describedby={errors[f.name] ? `adr-${f.name}-error` : undefined}
                className={`mt-1 w-full rounded-ui border bg-bg px-3 py-1.5 text-sm ${errors[f.name] ? "border-danger" : "border-border"}`} />
              {errors[f.name] ? <p id={`adr-${f.name}-error`} className="mt-1 text-sm text-danger">{errors[f.name]}</p> : null}
            </div>
          ))}
          <button type="submit" disabled={busy} className={buttonClass.primary}>Lưu địa chỉ</button>
          <button type="button" className={`ml-2 ${buttonClass.ghost}`} onClick={() => setForm(null)}>Bỏ qua</button>
        </form>
      ) : (
        <button type="button" className={`mt-3 ${buttonClass.secondary}`} onClick={() => { setErrors({}); setForm(EMPTY); }}>Thêm địa chỉ</button>
      )}
      <p role="alert" className="mt-2 text-sm text-danger">{problem}</p>
    </section>
  );
}
