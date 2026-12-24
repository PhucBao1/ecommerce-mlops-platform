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

export const MODES = [
  { mode: 1, name: "Chỉ tư vấn", text: "Trợ lý tìm, so sánh và giải thích. Bạn tự thêm vào giỏ và đặt hàng." },
  { mode: 2, name: "Làm theo lời bạn", text: "Trợ lý sửa giỏ hoặc hủy đơn khi bạn nhờ, và hỏi bạn trước mỗi lần làm." },
  { mode: 3, name: "Chọn đồ giúp bạn", text: "Trợ lý tự gom đồ vào giỏ rồi đưa bạn duyệt cả giỏ. Bạn là người thanh toán." },
] as const;
