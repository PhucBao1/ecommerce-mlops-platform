import type { Coupon, OrderStatus, ProductChange, SellerProduct } from "@ecom/api-client";
import { formatCents } from "@ecom/ui";

export const PRODUCT_STATUS: Record<SellerProduct["status"], string> = { DRAFT: "Bản nháp", ACTIVE: "Đang bán", HIDDEN: "Đã ẩn" };
export const ORDER_STATUS: Partial<Record<OrderStatus, string>> = {
  CONFIRMED: "Chờ gửi hàng", SHIPPED: "Đang giao", DELIVERED: "Đã giao", COMPLETED: "Hoàn thành", CANCELLED: "Đã hủy",
};
export const ACTION: Record<ProductChange["action"], string> = {
  create: "Tạo sản phẩm", update: "Sửa thông tin", price: "Đổi giá", publish: "Đăng bán", archive: "Ẩn sản phẩm", undo: "Hoàn tác",
};
export const REASON: Record<string, string> = { restock: "Nhập hàng", correction: "Đếm lại kho", damaged: "Hàng hỏng", return: "Khách trả lại" };
export const ADJUST_REASONS = ["restock", "correction", "damaged"] as const;
export const COUPON_STATUS: Record<Coupon["status"], string> = { SCHEDULED: "Chưa bắt đầu", ACTIVE: "Đang chạy", EXHAUSTED: "Hết lượt", ENDED: "Đã kết thúc" };
const FIELD: Record<string, string> = {
  title: "Tên", brand: "Thương hiệu", description: "Mô tả", features: "Điểm nổi bật", attributes: "Thuộc tính",
  images: "Ảnh", category_id: "Danh mục", price_cents: "Giá", status: "Trạng thái",
};

function show(field: string, value: unknown): string {
  if (value === undefined || value === null || value === "") return "trống";
  if (field === "price_cents") return formatCents(value as number);
  if (field === "status") return PRODUCT_STATUS[value as SellerProduct["status"]];
  if (Array.isArray(value)) return `${value.length} mục`;
  return String(value);
}

/** "Giá: $10.00 → $12.00". Danh sách chỉ ghi số mục. */
export function changeLines(change: ProductChange): string[] {
  return Object.entries(change.after).map(([k, v]) =>
    change.action === "create" ? `${FIELD[k] ?? k}: ${show(k, v)}` : `${FIELD[k] ?? k}: ${show(k, change.before[k])} → ${show(k, v)}`);
}

/** "12.5" → 1250; null nếu không phải số tiền hợp lệ. */
export function parseUsd(text: string): number | null {
  const m = /^\s*(\d{1,6})(?:[.,](\d{1,2}))?\s*$/.exec(text);
  return m ? Number(m[1]) * 100 + Number((m[2] ?? "").padEnd(2, "0")) : null;
}
