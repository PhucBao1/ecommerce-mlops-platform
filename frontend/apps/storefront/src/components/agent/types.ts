import type { UIMessage } from "ai";

export type ActionStatus = "PENDING" | "APPROVED" | "EXECUTED" | "FAILED" | "REJECTED" | "EXPIRED" | "CANCELLED";

/** Nội dung thẻ duyệt, do server dựng từ dữ liệu của giỏ và đơn chứ không từ lời của model. */
export interface AgentAction {
  id: string;
  tool: string;
  status: ActionStatus;
  preview: {
    items: { title: string; unit_price_cents: number; quantity: number; old_quantity?: number }[];
    total_cents: number | null;
    order_id?: string;
  };
  mandate_id: string | null;
  expires_at: string;
  /** Đơn trợ lý vừa đặt */
  order_id?: string | null;
  error?: string;
}

export interface AgentProduct {
  id: string;
  title: string;
  thumbnail_url: string | null;
  price_cents: number;
  rating_avg: number;
  rating_count: number;
}

export type AgentMessage = UIMessage<unknown, { action: AgentAction; products: AgentProduct[] }>;

export interface Decision {
  action_id: string;
  approved: boolean;
  mandate_id: string | null;
}

export interface PurchaseLimit {
  max_order_cents: number;
  left_cents: number;
  orders_left: number;
  categories: string[] | null;
  /** Tên gọi của địa chỉ; null khi địa chỉ đã bị xóa */
  address: string | null;
  expires_at: string;
}

export interface LimitOptions {
  categories: { id: string; name: string; level: number }[];
  addresses: { id: string; label: string; is_default: boolean }[];
}

export const MODES = [
  { mode: 1, name: "Chỉ tư vấn", text: "Trợ lý tìm, so sánh và giải thích. Bạn tự thêm vào giỏ và đặt hàng." },
  { mode: 2, name: "Làm theo lời bạn", text: "Trợ lý sửa giỏ hoặc hủy đơn khi bạn nhờ, và hỏi bạn trước mỗi lần làm." },
  { mode: 3, name: "Chọn đồ giúp bạn", text: "Trợ lý tự gom đồ vào giỏ rồi đưa bạn duyệt cả giỏ. Bạn là người thanh toán." },
  { mode: 4, name: "Mua trong hạn mức", text: "Bạn đặt trước số tiền, danh mục và thời hạn. Trợ lý tự đặt đơn trả tiền khi nhận hàng trong mức đó." },
] as const;
