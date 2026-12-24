# Design doc: returns

Trạng thái: Draft · Ngày: 24/12/2026 · Lát cắt: 3 · Service: cart-order (yêu cầu trả, tồn kho), payment-sim (hoàn tiền), storefront, seller
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [ledger-and-payout](ledger-and-payout.md), [checkout-saga](checkout-saga.md), [seller-center](seller-center.md), [ops-console](ops-console.md), [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 5

## 1. Bối cảnh và phạm vi
Lát 1 chỉ hoàn tiền khi hủy trước lúc gửi hàng, và luôn hoàn cả đơn. Doc này thêm trả hàng sau khi giao, theo từng món.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** người mua tự yêu cầu trả từng món; người bán có hạn trả lời; tiền hoàn đúng số đã trả; hàng còn bán được thì về kho.
- **Không phải:** đổi hàng (trả rồi mua lại), vận chuyển trả hàng thật, phí ship trả hàng, tải ảnh/video bằng chứng (lát 4).

## 3. Sản phẩm (lớp 1)
- Người mua: nút "Trả hàng/Hoàn tiền" ở đơn đã giao, trong 15 ngày. Chọn món, số lượng, lý do, ghi chú.
- Người bán: hàng đợi yêu cầu trả, có hạn 2 ngày.
- Metric: tỉ lệ trả theo sản phẩm và người bán; thời gian từ yêu cầu tới hoàn tiền; tỉ lệ yêu cầu tự duyệt do quá hạn.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`order_db`)
`returns(id, order_id, seller_id, user_id, kind{RETURN|REFUND_ONLY}, reason, note, status, refund_cents, deadline_at, version)`, `return_items(return_id, variant_id, quantity)`. Một yêu cầu chỉ gồm món của **một** người bán. Tổng số lượng trả của một món, tính cả yêu cầu đang mở, không vượt số đã mua; kiểm trong transaction có khóa dòng đơn hàng.

### 4.2 Máy trạng thái
```mermaid
stateDiagram-v2
  [*] --> REQUESTED: người mua gửi
  REQUESTED --> APPROVED: người bán đồng ý / quá 2 ngày
  REQUESTED --> REJECTED: người bán từ chối, có lý do
  REQUESTED --> CANCELLED: người mua rút lại
  REJECTED --> ESCALATED: người mua khiếu nại
  APPROVED --> RECEIVED: người bán nhận hàng
  APPROVED --> REFUNDING: chỉ hoàn tiền
  APPROVED --> CANCELLED: quá 7 ngày không gửi hàng
  RECEIVED --> REFUNDING: hàng đúng / quá 2 ngày
  RECEIVED --> ESCALATED: người bán báo hàng sai
  ESCALATED --> REFUNDING: ops chấp nhận
  ESCALATED --> CLOSED: ops bác
  REFUNDING --> REFUNDED: cổng xác nhận
```
Yêu cầu trả là **thực thể riêng**, không phải trạng thái của đơn: một đơn có thể trả nhiều lần, mỗi lần vài món. `RETURN_REQUESTED`/`RETURNED` từng dự tính trong GLOSSARY được thay bằng máy trạng thái này.

### 4.3 Tính tiền
- Tiền hoàn = giá đã trả của món đó, lấy từ `items_snapshot`, không lấy giá hiện tại.
- Đơn có mã giảm giá: phần giảm chia cho các món theo tỉ lệ giá. Món trả cuối cùng nhận phần còn lại, nên trả hết các món luôn bằng đúng số đã trả.
- Trước hay sau khi đơn hoàn thành thì tiền lấy từ tài khoản khác nhau, xem [ledger-and-payout](ledger-and-payout.md) 4.2.

### 4.4 Tồn kho
Khi nhận hàng, người bán chọn tình trạng. "Còn bán được" → `on_hand` tăng, phát `inventory.stock.adjusted.v1`. "Hỏng" → không cộng. `REFUND_ONLY` không đụng tới kho.

### 4.5 API
| Endpoint | Ai | Ghi chú |
|---|---|---|
| `POST /v1/orders/{id}/returns` | Chủ đơn | `Idempotency-Key`; ngoài 15 ngày → 409 `RETURN_WINDOW_CLOSED` |
| `GET /v1/returns`, `GET /v1/returns/{id}` | Chủ đơn | |
| `POST /v1/returns/{id}:cancel`, `:escalate` | Chủ đơn | |
| `GET /v1/seller/returns`, `POST /v1/seller/returns/{id}:approve`, `:reject`, `:receive`, `:dispute` | Người bán | Chỉ món của shop mình |
| `POST /v1/internal/returns/{id}:resolve` | Ops/admin | Giao diện ở lát 4 |

### 4.6 Event và bước bù
`order.return.requested.v1` / `.approved.v1` / `.rejected.v1` / `.refunded.v1`. Gọi hoàn tiền ngoài transaction, khóa suy ra từ `return_id`; lỗi thì ở lại `REFUNDING` và job thử lại, giống hoàn tiền đơn hủy.

## 5. ML/AI (lớp 3)
Không ở lát 3. Lý do trả là dữ liệu cho chất lượng listing; tỉ lệ trả là đặc trưng fraud (lát 4). Gợi ý: sản phẩm đã trả tính như không thích.

## 6. Vận hành (lớp 4)
- Metric: yêu cầu theo trạng thái, số quá hạn, thời gian ở `REFUNDING`. Cảnh báo khi có yêu cầu ở `REFUNDING` quá 1 giờ.
- Test bắt buộc: hai yêu cầu cùng lúc cho cùng món không trả quá số đã mua; bấm hoàn hai lần chỉ hoàn một lần; trả hết từng món bằng đúng tổng đã trả.

## 7. Bảo mật và quyền riêng tư
- Kiểm chủ đơn như C6, kiểm `seller_id` như C9 của THREAT_MODEL_checkout.
- Ghi chú của người mua có thể chứa thông tin cá nhân: chỉ lưu trong `order_db`, không vào event.
- Agent mua sắm được soạn yêu cầu trả nhưng người mua phải duyệt.

## 8. Phương án đã cân nhắc
- Thêm trạng thái trả hàng vào đơn: loại, không biểu diễn được trả một phần.
- Không cho người bán từ chối: đơn giản nhưng không giống sàn thật và không có dữ liệu tranh chấp.

## 9. Câu hỏi mở
- Có cho trả vì đổi ý không? Shopee chỉ cho một số nhóm khách. Đề xuất: cho, để có dữ liệu.
- Danh mục không được trả: chưa có trong catalog.

## 10. Nguồn
[Shopee — trả hàng, hoàn tiền](https://shopee.vn/blog/cach-tra-hang-hoan-tien-tren-shopee/) 📗 (15 ngày) · [Shopee Mall — xử lý hàng trả](https://banhang.shopee.vn/edu/article/22227) 📘 (người bán có 2 ngày khiếu nại sau khi nhận). Tự duyệt khi người bán không trả lời và hạn 7 ngày gửi hàng là lựa chọn của dự án.
