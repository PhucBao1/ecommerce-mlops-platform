/** Nhãn trả hàng dùng chung cho khách và người bán. */
export const RETURN_STATUS: Record<string, string> = {
  REQUESTED: "Chờ shop trả lời", APPROVED: "Chờ khách gửi hàng", SENT: "Hàng đang về shop", REJECTED: "Shop từ chối",
  ESCALATED: "Sàn đang xem xét", REFUNDING: "Đang hoàn tiền", REFUNDED: "Đã hoàn tiền", CLOSED: "Sàn không chấp nhận", CANCELLED: "Đã hủy yêu cầu",
};
export const RETURN_REASON: Record<string, string> = {
  defective: "Hàng lỗi, hỏng", wrong_item: "Giao sai hàng", not_as_described: "Khác mô tả", missing_parts: "Thiếu hàng, thiếu phụ kiện", changed_mind: "Đổi ý",
};
