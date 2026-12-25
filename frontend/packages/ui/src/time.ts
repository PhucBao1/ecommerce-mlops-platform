const time = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" });
export const formatTime = (iso: string) => time.format(new Date(iso));

/** Mã đơn ngắn cho người đọc; URL và hỗ trợ vẫn dùng mã đầy đủ. */
export const shortOrderId = (id: string) => id.replace(/^ord_/, "").slice(0, 8).toUpperCase();
