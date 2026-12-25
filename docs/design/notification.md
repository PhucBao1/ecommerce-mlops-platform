# Design doc: notification

Trạng thái: Implemented · Ngày: 12/12/2026 · Lát cắt: 2 · Service: notification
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
| Agent đã đặt đơn thay bạn | `order.order.confirmed.v1` có `actor.type=agent` (phát cùng transaction với đơn, nên agent chết ngay sau khi đặt vẫn báo được) | app + email | **Không** (bắt buộc — đơn bằng tiền của user) |
| Có hành động chờ bạn duyệt | `agent.action.proposed.v1` khi user không còn kết nối khung chat | app | Có |
| Đơn đã xác nhận / bị hủy / bị từ chối | `order.order.confirmed.v1`, `.cancelled.v1`, `.rejected.v1` | app + email | Email tắt được |
| Đơn đang giao / đã giao, mời đánh giá | `order.order.shipped.v1`, `.delivered.v1` | app | Có |
| Trả hàng được chấp nhận | `order.return.approved.v1` | app | Có |
| Trả hàng bị từ chối / đã hoàn tiền | `order.return.rejected.v1`, `.refunded.v1` | app, email | Tắt được email |
| Ủy quyền / mandate sắp hết hạn | job identity | app | Có |
- Biểu tượng chuông ở header storefront, số chưa đọc, danh sách; bấm vào mở đúng đơn/hành động.
- Thông báo "agent đã đặt đơn" có nút **Hủy đơn** ngay trong thông báo.
- Chưa cài: nhắc ủy quyền/mandate sắp hết hạn (identity chưa phát event).
- Metric: độ trễ event → hiển thị, tỉ lệ mở, tỉ lệ hủy từ thông báo.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`notification_db`)
`notifications(id, user_id, type, title, body, link, order_id, in_app, source_event_id UNIQUE, read_at, created_at)`, `preferences(user_id, type, channel, enabled)` (không có dòng = bật), `email_deliveries(notification_id, status, attempts, next_attempt_at, last_error)`, `processed_events`.

### 4.2 Xử lý
- Consumer idempotent (events-and-outbox 4.3); `source_event_id` UNIQUE chặn tạo trùng.
- Nội dung tiếng Việt dựng ngay từ event (mã đơn, số món, tổng tiền), không gọi thêm service nào.
- Bỏ qua event mô phỏng và event cũ hơn 24 giờ (`MAX_EVENT_AGE_HOURS`): consumer mới bật đọc lại từ đầu topic, không có mốc này thì khách nhận hàng loạt thông báo cũ.
- Email: hàng đợi `email_deliveries`, job 2 giây một lần, tối đa 3 lần (cách 10 giây, 1 phút). Dev gửi vào Mailpit (`http://mail.localhost`), không có thư nào ra ngoài.
- Địa chỉ email hỏi lúc gửi: `GET /v1/internal/users/{id}/contact` của identity, chỉ nhận `svc-notification`. Identity đọc từ Keycloak bằng `svc-identity` (quyền `view-users`), không lưu bản sao. Email chưa xác minh thì không gửi (`SKIPPED`).
- Agent gửi cờ `user_connected` trong `agent.action.proposed.v1`; notification chỉ tạo thông báo "chờ duyệt" khi cờ = false.

### 4.3 Đưa tới trình duyệt
- `GET /v1/notifications?page_token=`, `POST /v1/notifications/{id}:read`, `POST /v1/notifications:read_all`, `GET|PUT /v1/notifications/preferences`.
- `GET /v1/notifications/stream` (SSE) qua BFF: event `unread` khi vừa nối và mỗi khi có thông báo mới; client đọc nội dung bằng API danh sách. Kết nối đóng sau 5 phút để BFF kiểm lại phiên; tối đa 5 kết nối mỗi khách.
- Worker và API là hai tiến trình, nên worker `pg_notify` trong transaction tạo thông báo và API `LISTEN`. Chạy nhiều instance không cần Redis pub/sub.

## 5. ML/AI (lớp 3)
Không.

## 6. Vận hành (lớp 4)
- Metric: `notifications_created_total`, `notification_delay_seconds`, `notification_emails_total`, `notification_streams`.
- Cảnh báo: `AgentOrderNotificationSlow` (trễ > 60 giây), `NotificationWorkerDown`, `NotificationEmailFailed`; xử lý theo RB-10 trong [RUNBOOKS](../operations/RUNBOOKS.md).

## 7. Bảo mật và quyền riêng tư
- Nội dung thông báo không chứa địa chỉ/SĐT; email chỉ ghi mã đơn, tổng tiền, link.
- Link trong email dẫn về storefront (đăng nhập lại nếu cần), không chứa token.
- Xóa tài khoản (`identity.user.deleted.v1`) → xóa thông báo và tùy chọn của user. Chưa cài: identity chưa phát event này.

## 8. Phương án đã cân nhắc
- Mỗi service tự gửi thông báo: trùng logic, khó tắt theo loại; loại.
- WebSocket thay SSE: không cần hai chiều; SSE đơn giản hơn và đi qua BFF dễ.

## 9. Câu hỏi mở
- Có gửi thông báo trình duyệt (Web Push) cho "agent đã đặt đơn" không? Đề xuất: lát 5.

## 10. Nguồn
Thiết kế dựa trên các mẫu đã chọn trong dự án (events-and-outbox, BFF); không research thêm cho doc này.
