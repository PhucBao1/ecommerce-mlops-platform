import type { CartLine, OrderStatus } from "@ecom/api-client";

export const STATUS_LABEL: Record<OrderStatus, string> = {
  PENDING: "Đang xử lý",
  AWAITING_PAYMENT: "Chờ thanh toán",
  CONFIRMED: "Đã xác nhận",
  SHIPPED: "Đang giao",
  DELIVERED: "Đã giao",
  COMPLETED: "Hoàn thành",
  CANCELLED: "Đã hủy",
  REJECTED: "Không đặt được",
};

export const REASON_LABEL: Record<string, string> = {
  PAYMENT_FAILED: "Thanh toán không thành công",
  EXPIRED: "Quá thời gian thanh toán",
  USER_CANCELLED: "Bạn đã hủy đơn",
  OUT_OF_STOCK: "Sản phẩm hết hàng",
};

export function statusTone(status: OrderStatus): string {
  if (status === "CANCELLED" || status === "REJECTED") return "text-danger";
  if (status === "PENDING" || status === "AWAITING_PAYMENT") return "text-warning";
  return "text-success";
}

const time = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" });
export const formatTime = (iso: string) => time.format(new Date(iso));
/** Mã ngắn cho người đọc; URL và hỗ trợ vẫn dùng mã đầy đủ. */
export const shortId = (id: string) => id.replace(/^ord_/, "").slice(0, 8).toUpperCase();

/** Vấn đề khiến dòng này chưa đặt được; null nếu ổn. */
export function lineIssue(line: CartLine): string | null {
  if (line.available <= 0) return "Hết hàng. Bỏ sản phẩm này để tiếp tục.";
  if (line.quantity > line.available) return `Chỉ còn ${line.available} cái. Giảm số lượng để tiếp tục.`;
  return null;
}
