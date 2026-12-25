"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

import type { Cart, CheckoutRequest } from "@ecom/api-client";
import { buttonClass, formatCents } from "@ecom/ui";

import { CouponField, type AppliedCoupon } from "@/components/coupon-field";
import { ADDRESS_FIELDS, addressErrors, normalizePhone, type AddressField, type AddressErrors } from "@/lib/address";
import { problemText, send } from "@/lib/post";

interface Props {
  cart: Cart;
  checkoutKey: string;
  defaults: Record<AddressField, string>;
  /** Giỏ do trợ lý chọn mà khách đã duyệt (chế độ 3) */
  mandateId?: string;
}

export function CheckoutForm({ cart, checkoutKey, defaults, mandateId }: Props) {
  const router = useRouter();
  // Giữ khóa của lần mở trang đầu tiên: trang tải lại dữ liệu (giá đổi) vẫn là cùng một lần đặt
  const [key] = useState(checkoutKey);
  const [address, setAddress] = useState<Record<AddressField, string>>(defaults);
  const [method, setMethod] = useState<CheckoutRequest["payment_method"]>("simulated");
  const [errors, setErrors] = useState<AddressErrors>({});
  const [notice, setNotice] = useState<{ text: string; href?: string; link?: string } | null>(null);
  const [coupon, setCoupon] = useState<AppliedCoupon | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  function showErrors(found: AddressErrors) {
    setErrors(found);
    const first = ADDRESS_FIELDS.find((f) => found[f.name]);
    if (first) form.current?.querySelector<HTMLInputElement>(`[name=${first.name}]`)?.focus();
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setNotice(null);
    const found = addressErrors(address);
    showErrors(found);
    if (Object.keys(found).length > 0) return;
    setBusy(true);
    const result = await send<{ order_id: string; payment_redirect_url: string | null }>(
      "POST",
      "/api/checkout",
      {
        address: { ...address, phone: normalizePhone(address.phone) },
        payment_method: method,
        expected_total_cents: coupon?.total_cents ?? cart.total_cents,
        ...(coupon ? { coupon_code: coupon.code } : {}),
        ...(mandateId ? { mandate_id: mandateId } : {}),
      } satisfies CheckoutRequest,
      { "Idempotency-Key": key },
    );
    if (result.ok) {
      // Giữ nút ở trạng thái bận tới khi rời trang
      if (result.data.payment_redirect_url) location.assign(result.data.payment_redirect_url);
      else {
        router.push(`/orders/${result.data.order_id}`);
        router.refresh();
      }
      return;
    }
    setBusy(false);
    const { code, errors: details = [] } = result.problem;
    if (code === "MANDATE_CART_CHANGED" || code === "MANDATE_NOT_ACTIVE") {
      // US-2.4 AC2: xem giỏ với giá hiện tại rồi tự quyết, coi như duyệt lại
      setNotice({
        text: code === "MANDATE_CART_CHANGED" ? "Giỏ hoặc giá đã khác lúc bạn duyệt." : "Lần duyệt giỏ này đã hết hạn.",
        href: "/cart", link: "Xem lại giỏ rồi đặt",
      });
      router.refresh();
    } else if (code.startsWith("COUPON_")) {
      setCoupon(null);
      setNotice({ text: `${problemText(result.problem)}. Đơn chưa được đặt, bạn xem lại tổng tiền.` });
    } else if (code === "PRICE_CHANGED") {
      setCoupon(null);
      setNotice({ text: "Giá vừa thay đổi. Bạn xem lại tổng tiền mới rồi bấm Đặt hàng." });
      router.refresh();
    } else if (["OUT_OF_STOCK", "ITEM_UNAVAILABLE", "CART_CHANGED", "CART_EMPTY"].includes(code)) {
      setNotice({ text: problemText(result.problem), href: "/cart", link: "Xem lại giỏ hàng" });
    } else if (code === "TOO_MANY_OPEN_ORDERS" || code === "IDEMPOTENCY_KEY_REUSED") {
      setNotice({
        text: code === "IDEMPOTENCY_KEY_REUSED" ? "Đơn này đã được tạo trước khi bạn sửa thông tin." : problemText(result.problem),
        href: "/orders", link: "Xem đơn hàng",
      });
    } else if (code === "INVALID_REQUEST" && details.some((d) => d.field.startsWith("address."))) {
      showErrors(Object.fromEntries(details.map((d) => [d.field.replace("address.", ""), "Giá trị chưa hợp lệ"])));
    } else if (result.status === 401) {
      setNotice({ text: "Phiên đăng nhập đã hết hạn.", href: "/login?callbackUrl=/checkout", link: "Đăng nhập lại" });
    } else {
      setNotice({ text: problemText(result.problem) });
    }
  }

  return (
    <form ref={form} onSubmit={submit} noValidate className="mt-6 grid gap-8 md:grid-cols-[1fr_20rem]">
      <div className="space-y-8">
        <fieldset className="space-y-4">
          <legend className="text-lg font-semibold">1. Địa chỉ nhận hàng</legend>
          {ADDRESS_FIELDS.map((f) => {
            const error = errors[f.name];
            return (
              <div key={f.name}>
                <label htmlFor={f.name} className="text-sm font-medium">{f.label}</label>
                <input
                  id={f.name}
                  name={f.name}
                  autoComplete={f.autoComplete}
                  inputMode={f.inputMode}
                  maxLength={200}
                  value={address[f.name]}
                  onChange={(e) => {
                    setAddress({ ...address, [f.name]: e.target.value });
                    setErrors({ ...errors, [f.name]: undefined });
                  }}
                  aria-invalid={!!error}
                  aria-describedby={error ? `${f.name}-error` : undefined}
                  className={`mt-1 w-full rounded-ui border bg-surface px-3 py-2 text-sm ${error ? "border-danger" : "border-border"}`}
                />
                {error ? <p id={`${f.name}-error`} className="mt-1 text-sm text-danger">{error}</p> : null}
              </div>
            );
          })}
        </fieldset>
        <fieldset>
          <legend className="text-lg font-semibold">2. Phương thức thanh toán</legend>
          <div className="mt-3 space-y-2">
            {([["simulated", "Thanh toán online (thử nghiệm)", "Chuyển sang trang thanh toán giả lập, không trừ tiền thật."],
               ["cod", "Thanh toán khi nhận hàng", "Trả tiền mặt cho người giao."]] as const).map(([value, title, note]) => (
              <label key={value} className="flex cursor-pointer gap-3 rounded-ui border border-border p-3 has-checked:border-accent">
                <input type="radio" name="payment_method" value={value} checked={method === value} onChange={() => setMethod(value)} className="mt-1" />
                <span className="text-sm"><span className="font-medium">{title}</span><br /><span className="text-muted">{note}</span></span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      <section aria-labelledby="review" className="self-start rounded-ui bg-surface p-5">
        <h2 id="review" className="text-lg font-semibold">3. Xem lại đơn</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {cart.items.map((i) => (
            <li key={i.variant_id} className="flex justify-between gap-3">
              <span lang="en" className="line-clamp-2">{i.quantity} × {i.title}</span>
              <span className="shrink-0">{formatCents(i.line_total_cents)}</span>
            </li>
          ))}
        </ul>
        <CouponField applied={coupon} onChange={setCoupon} />
        <p className="mt-1 flex justify-between text-sm"><span>Vận chuyển</span><span>Miễn phí</span></p>
        <p className="mt-1 flex justify-between text-lg font-semibold"><span>Tổng cộng</span><span>{formatCents(coupon?.total_cents ?? cart.total_cents)}</span></p>
        <div role="alert" className="mt-3 text-sm text-danger">
          {notice ? <>{notice.text} {notice.href ? <Link href={notice.href} className="font-medium underline">{notice.link}</Link> : null}</> : null}
        </div>
        <button type="submit" disabled={busy} className={`mt-3 w-full ${buttonClass.primary} py-2.5`}>{busy ? "Đang đặt hàng…" : "Đặt hàng"}</button>
      </section>
    </form>
  );
}
