# Design doc: notification

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 2 · Service: notification
Liên quan: [PRD lát 2](../product/prd/slice-2.md), [EVENT_GUIDELINES](../architecture/EVENT_GUIDELINES.md), [events-and-outbox](events-and-outbox.md), [agent-v2](agent-v2.md), [delegation-and-mandates](delegation-and-mandates.md), [checkout-saga](checkout-saga.md), [DATA_PRIVACY](../security/DATA_PRIVACY.md)

## 1. Bối cảnh và phạm vi
Chưa có thông báo nào. Lát 2 cần vì: (1) agent đặt đơn ở chế độ 4 khi user không nhìn khung chat — user **phải** được báo ngay và hủy được; (2) hành động chờ duyệt khi user đã rời khung chat; (3) trạng thái đơn hàng.
Phạm vi: thông báo trong app + email (môi trường dev dùng hộp thư giả). Không push di động, không SMS.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** mọi đơn do agent tạo có thông báo trong ≤ 10 giây; không gửi trùng; user tắt được từng loại (trừ loại bắt buộc).
- **Không phải:** email marketing (cần đồng ý `marketing`, để sau).

## 3. Sản phẩm (lớp 1)
| Loại | Nguồn event | Kênh | Tắt được? |
|---|---|---|---|
| Agent đã đặt đơn thay bạn | `agent.action.executed.v1` (tool `checkout`) | app + email | **Không** (bắt buộc — đơn bằng tiền của user) |
| Có hành động chờ bạn duyệt | `agent.action.proposed.v1` khi user không còn kết nối khung chat | app | Có |
| Đơn đã xác nhận / bị hủy / bị từ chối | `order.order.confirmed.v1`, `.cancelled.v1`, `.rejected.v1` | app + email | Email tắt được |
| Đơn đang giao / đã giao, mời đánh giá | `order.order.shipped.v1`, `.delivered.v1` | app | Có |
| Ủy quyền / mandate sắp hết hạn | job identity | app | Có |
- Biểu tượng chuông ở header storefront, số chưa đọc, danh sách; bấm vào mở đúng đơn/hành động.
- Thông báo "agent đã đặt đơn" có nút **Hủy đơn** ngay trong thông báo.
- Metric: độ trễ event → hiển thị, tỉ lệ mở, tỉ lệ hủy từ thông báo.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`notification_db`)
`notifications(id, user_id, type, title, body, link, source_event_id UNIQUE, read_at, created_at)`, `preferences(user_id, type, channel, enabled)`, `deliveries(notification_id, channel, status, attempts, last_error)`, `processed_events`.

### 4.2 Xử lý
- Consumer idempotent (events-and-outbox 4.3); `source_event_id` UNIQUE chặn tạo trùng.
- Template tiếng Việt theo `type` (Jinja2), chỉ dùng ID + dữ liệu tối thiểu; lấy thêm chi tiết đơn bằng API cart-order (service account) — event không chứa địa chỉ.
- Email: SMTP; dev dùng hộp thư giả chạy trong compose (ví dụ Mailpit, *chưa research*); gửi qua hàng đợi nội bộ, retry 3 lần.
- **Không biết user có đang ở khung chat không** → agent gửi kèm cờ `user_connected` trong `agent.action.proposed.v1`; notification chỉ tạo thông báo "chờ duyệt" khi cờ = false.

### 4.3 Đưa tới trình duyệt
- `GET /v1/notifications?page_token=`, `POST /v1/notifications/{id}:read`, `POST /v1/notifications:read_all`.
- `GET /v1/notifications/stream` (SSE) qua BFF: gửi thông báo mới cho phiên đang mở; mất kết nối thì client tải lại danh sách. Một instance ở lát 2 → giữ kết nối trong bộ nhớ, nhiều instance thì cần Redis pub/sub (*để sau*).

### 4.4 Event mới cần thêm vào danh mục
`order.order.shipped.v1`, `order.order.delivered.v1` (đã có trạng thái trong checkout-saga nhưng chưa có trong EVENT_GUIDELINES).

## 5. ML/AI (lớp 3)
Không.

## 6. Vận hành (lớp 4)
- Metric: thông báo tạo theo loại, độ trễ event → tạo, email lỗi, kết nối SSE đang mở.
- Cảnh báo: thông báo bắt buộc (agent đặt đơn) trễ > 60 giây.

## 7. Bảo mật và quyền riêng tư
- Nội dung thông báo không chứa địa chỉ/SĐT; email chỉ ghi mã đơn, tổng tiền, link.
- Link trong email dẫn về storefront (đăng nhập lại nếu cần), không chứa token.
- Xóa tài khoản (`identity.user.deleted.v1`) → xóa thông báo và tùy chọn của user.

## 8. Phương án đã cân nhắc
- Mỗi service tự gửi thông báo: trùng logic, khó tắt theo loại; loại.
- WebSocket thay SSE: không cần hai chiều; SSE đơn giản hơn và đi qua BFF dễ.

## 9. Câu hỏi mở
- Có gửi thông báo trình duyệt (Web Push) cho "agent đã đặt đơn" không? Đề xuất: lát 5.

## 10. Nguồn
Thiết kế dựa trên các mẫu đã chọn trong dự án (events-and-outbox, BFF); không research thêm cho doc này.
