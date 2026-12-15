const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

/** Tiền là số nguyên cent USD (ADR-0013) → "$159.00". */
export function formatCents(cents: number): string {
  return usd.format(cents / 100);
}
