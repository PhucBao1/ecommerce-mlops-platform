/** Kiểm địa chỉ ngay tại form (US-1.7 AC2). cart-order kiểm lại; quy tắc ở đây phải không chặt hơn. */
export type AddressField = "full_name" | "phone" | "line" | "province";
export type AddressErrors = Partial<Record<AddressField, string>>;

/** "090 123-45.67" → "0901234567" */
export const normalizePhone = (value: string) => value.replace(/[\s.()-]/g, "");

export function addressErrors(a: Record<AddressField, string>): AddressErrors {
  const errors: AddressErrors = {};
  if (a.full_name.trim().length < 2) errors.full_name = "Nhập họ và tên người nhận";
  if (!/^\+?[0-9]{8,15}$/.test(normalizePhone(a.phone))) errors.phone = "Số điện thoại gồm 8–15 chữ số";
  if (a.line.trim().length < 5) errors.line = "Nhập số nhà, tên đường và phường/xã";
  if (a.province.trim().length < 2) errors.province = "Nhập tỉnh hoặc thành phố";
  return errors;
}
