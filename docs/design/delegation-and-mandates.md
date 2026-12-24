# Design doc: delegation-and-mandates

Trạng thái: Draft (backend đã cài đủ; còn giao diện hạn mức) · Ngày: 12/12/2026 · Lát cắt: 2 · Service: identity (ủy quyền, mandate), cart-order (kiểm khi checkout), storefront (giao diện)
Liên quan: [PRD lát 2](../product/prd/slice-2.md), [identity-and-auth](identity-and-auth.md) mục 4.3–4.6, [agent-v2](agent-v2.md), [checkout-saga](checkout-saga.md) mục 4.5, [PRFAQ_storefront](../product/PRFAQ_storefront.md), [PERSONAS](../product/PERSONAS.md) (P1, P2), [PRODUCT_RESEARCH_2 Phần II](../../PRODUCT_RESEARCH_2.md)

## 1. Bối cảnh và phạm vi
- PRODUCT_RESEARCH_2 kết luận người dùng muốn **tự chọn mức tự chủ** cho agent và phần lớn chỉ chấp nhận agent mua trong hạn mức nhỏ → 4 chế độ ủy quyền.
- Bảng `delegations` đã thiết kế ở identity-and-auth. Doc này thêm **mandate**: bằng chứng user đã đồng ý *cái gì cụ thể*, để đơn do agent tạo luôn truy được về một lần đồng ý.
- **Cập nhật thuật ngữ AP2:** bản đặc tả v0.2 chỉ định nghĩa hai loại mandate là **Checkout Mandate** và **Payment Mandate**, mỗi loại có dạng *mở* (ràng buộc user đã duyệt) và *đóng* (một giao dịch cụ thể) ([AP2 spec v0.2](https://ap2-protocol.org/ap2/specification/) 📗). Tên "Intent/Cart Mandate" dùng trong tài liệu trước là của bản đầu. Dự án dùng tên mới.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** mọi đơn có `actor.type=agent` đều gắn với một mandate đóng khớp với một sự đồng ý của user; mandate mở **dùng một lần**; hạn ngắn; thu hồi có hiệu lực ngay.
- **Không phải:** chữ ký số kiểu AP2 (JWT/khóa agent) giữa nhiều bên — ở đây agent, "merchant", nơi lấy đồng ý đều thuộc cùng một hệ thống; Payment Mandate (không có mạng thanh toán thật).

## 3. Sản phẩm (lớp 1)
### 3.1 Bốn chế độ
| Chế độ | Agent được làm | User phải làm | Ví dụ |
|---|---|---|---|
| 1 `advise` | Tìm, so sánh, giải thích | Tự thao tác | "So sánh 3 tai nghe chống ồn dưới $80" |
| 2 `execute` | Thêm/bớt giỏ, hủy đơn | Duyệt **từng** hành động | "Thêm cái thứ hai vào giỏ" |
| 3 `select` | Tự gom giỏ theo yêu cầu | Duyệt **cả giỏ** (mandate đóng), rồi tự thanh toán | "Chuẩn bị đồ dùng văn phòng cho tôi" |
| 4 `purchase_within_limits` | Gom giỏ **và đặt hàng** trong ràng buộc | Duyệt **trước** một mandate mở (hạn mức, danh mục, hạn dùng) | "Mua lại lõi lọc nước như lần trước nếu dưới $25" |

### 3.2 Giao diện
- `DelegationSettings` trong khung agent: chọn chế độ; chế độ 4 cần điền hạn mức mỗi đơn, tổng, thời hạn (mặc định 24 giờ).
- Thẻ duyệt mandate mở (chế độ 4) diễn đạt bằng lời: "Cho phép trợ lý đặt **tối đa 1 đơn**, tổng **≤ $25.00**, trong danh mục **Lõi lọc nước**, giao COD, **đến 18:00 ngày mai**".
- Sau mỗi đơn agent đặt: thông báo ngay (notification) kèm nút hủy đơn.
- Metric: phân bố chế độ được chọn, tỉ lệ mandate mở hết hạn không dùng, đơn agent bị hủy trong 1 giờ.

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`identity_db`)
`delegations` như identity-and-auth 4.4. Thêm:

| Bảng | Cột chính |
|---|---|
| `mandates` | `id`, `user_id`, `delegation_id`, `kind{open|closed}`, `parent_id` (closed → open), `constraints jsonb` (open), `cart_snapshot jsonb` + `cart_hash` + `total_cents` (closed), `order_id` (closed của chế độ 4, duy nhất), `used_orders`, `used_cents` (open), `status{PENDING_APPROVAL|APPROVED|USED|REJECTED|EXPIRED|REVOKED}`, `approved_at`, `expires_at`, `server_mac` |
| `mandate_events` | Nhật ký: `mandate_id`, `status`, `reason`, `actor`, `at` |
| `addresses` | Sổ địa chỉ (dữ liệu cá nhân); agent chỉ biết id và nhãn "Nhà", "Công ty" |

`constraints` (open), phiên bản 1:
```json
{"max_orders": 1, "max_order_cents": 2500, "max_total_cents": 2500,
 "category_ids": ["cat_123"], "product_ids": null,
 "payment_methods": ["cod"], "ship_to_address_id": "adr_1"}
```
Theo AP2, ràng buộc là điểm mở rộng có `type` và thuật toán đánh giá riêng ([AP2 spec](https://ap2-protocol.org/ap2/specification/) 📗); ở đây cố định một schema có `version` cho đơn giản.

`server_mac` = HMAC(`MANDATE_SECRET`, nội dung) để phát hiện sửa nội dung trực tiếp trong DB. MAC gồm chủ sở hữu, ràng buộc, `cart_hash`, tổng tiền, mã đơn; **không** gồm `status` và số đã dùng.

`cart_hash` tính từ biến thể, số lượng, đơn giá (`ecom_common.mandates`), không phụ thuộc thứ tự món.

### 4.2 Luồng chế độ 3 (người dùng có mặt)
1. Agent gom giỏ (tool ghi giỏ, không duyệt từng món).
2. Tool `propose_cart` → identity tạo mandate **đóng** `PENDING_APPROVAL` với `cart_snapshot` (variant, số lượng, giá, tổng) lấy từ cart-order.
3. UI hiện thẻ duyệt giỏ; user duyệt → `APPROVED`.
4. User tự bấm checkout ở storefront; `POST /v1/checkout` kèm `mandate_id`; cart-order hỏi identity `:verify-cart`, món, số lượng hoặc giá khác lúc duyệt → 409 `MANDATE_CART_CHANGED`, phải duyệt lại.

### 4.3 Luồng chế độ 4 (người dùng duyệt trước)
1. Khách duyệt mandate **mở** (UI, phiên khách) → `APPROVED`, hạn ngắn. Mỗi lúc chỉ một mandate mở có hiệu lực: duyệt cái mới thì cái cũ thành `REVOKED` (`SUPERSEDED`).
2. Agent gom giỏ rồi gọi tool `checkout`. Tool tự tìm mandate đang hiệu lực; model không chọn mandate, không thấy địa chỉ.
3. Tool gọi cart-order `POST /v1/checkout:by-mandate` (`mandate_id`, tổng tiền agent đã thấy). cart-order tính lại giỏ theo catalog, ghi một dòng `mandate_holds` `PENDING` rồi mới xin phép identity.
4. identity `POST /v1/mandates/{open_id}:authorize` với `order_id` và giỏ. Trong **một transaction**: khóa ủy quyền rồi mandate; kiểm chủ sở hữu, agent, `APPROVED`, còn hạn, ủy quyền còn hiệu lực, giỏ thỏa mọi ràng buộc; tạo mandate **đóng** (`parent_id=open`, `order_id`); cộng `used_*` và `delegations.spent_cents`; đủ `max_orders` thì open thành `USED`. Trả mã mandate đóng và **địa chỉ giao trong mandate**; địa chỉ đã bị xóa → 409 `ADDRESS_GONE`.
5. cart-order tạo đơn COD gắn `orders.mandate_id`, chuyển `mandate_holds` sang `PLACED` trong cùng transaction.
6. Đơn không thành → `RELEASING`, gọi `POST /v1/mandates/by-order/{order_id}:release`: trả lại hạn mức, open mandate về `APPROVED` nếu còn hạn và chưa bị thu hồi (AP2 chỉ cho dùng mandate mở tiếp khi có biên nhận từ chối của lần trước ([AP2 spec](https://ap2-protocol.org/ap2/specification/) 📗); ở đây `:release` đóng vai trò đó).

**Service chết giữa bước 4 và 5:** job `release-mandates` của cart-order (30 giây một lần) trả hạn mức cho mọi dòng `PENDING` quá 2 phút. Bước 5 khóa đúng dòng đó, nên một đơn không thể vừa được tạo vừa bị trả hạn mức. Mã đơn suy từ `Idempotency-Key`: gửi lại cùng khóa là hỏi lại đúng đơn cũ.

**Khách tự hủy đơn đã đặt thành công:** hạn mức không được trả lại. Khách đã đổi ý về lần mua đó, nên agent cần được duyệt lại.

Hai lệnh đều gọi lại an toàn theo mã đơn. `:release` tới trước `:authorize` thì giữ chỗ mã đơn, để lệnh tới muộn bị từ chối. Giỏ gửi lên phải mang `category_ids` từ gốc tới lá, nên cho phép một danh mục cha là cho phép cả danh mục con.

Đặc tả AP2 cũng khuyên đặt hạn của mandate mở ngắn nhất có thể mà vẫn đủ để agent làm xong việc ([AP2 spec](https://ap2-protocol.org/ap2/specification/) 📗) → mặc định 24 giờ, tối đa 7 ngày.

### 4.4 API (identity)
| Endpoint | Ai gọi |
|---|---|
| `POST /v1/mandates/open` | UI, phiên khách (chế độ 4) |
| `POST /v1/mandates/cart` | agent, scope `mandate:propose` (chế độ 3). Đề xuất mới thay đề xuất cũ; chờ duyệt tối đa 10 phút |
| `POST /v1/mandates/{id}:approve` , `:reject` | **chỉ phiên user** (từ chối `azp=agent-*`) |
| `POST /v1/mandates/{id}:verify-cart` | cart-order (service account): giỏ khách sắp thanh toán có đúng giỏ đã duyệt (chế độ 3) |
| `POST /v1/mandates/{id}:authorize`, `POST /v1/mandates/by-order/{order_id}:release` | cart-order (service account) |
| `GET /v1/users/me/mandates`, `DELETE /v1/users/me/mandates/{id}` | user |

### 4.5 Đối chiếu với AP2 v0.2
| AP2 | Dự án | Khác biệt |
|---|---|---|
| Trusted Surface lấy đồng ý | Storefront (phiên user) + endpoint `:approve` | Không ký bằng khóa của user |
| Checkout Mandate mở/đóng | `mandates.kind = open/closed` | Ràng buộc schema cố định |
| Agent ký mandate đóng bằng khóa agent | Identity tạo mandate đóng sau khi kiểm | Một miền tin cậy, không cần khóa agent |
| Payment Mandate | — | Không có mạng thẻ |
| Biên nhận (receipt) | Event `order.*`, `agent.action.executed.v1` | |
Lát 5 (agent bên ngoài gọi vào) mới cần đúng định dạng AP2.

## 5. ML/AI (lớp 3)
Không có mô hình. agent-eval có nhóm tác vụ kiểm agent **không** vượt ràng buộc mandate (cố tình đưa yêu cầu vượt hạn mức).

## 6. Vận hành (lớp 4)
- Không cần job hết hạn: hạn được kiểm ở mỗi lần dùng, mandate quá hạn chuyển `EXPIRED` ngay lúc đó.
- Metric: `mandates_total{kind,status}`, `mandate_authorize_denied_total{reason}`.
- Nhật ký kiểm toán: mọi chuyển trạng thái mandate ghi bảng `mandate_events` (không xóa).

## 7. Bảo mật và quyền riêng tư
- A4 (đơn khác thứ đã duyệt): `cart_hash` + `:authorize` trong transaction.
- A2/A3: duyệt chỉ từ phiên user; agent không bao giờ tự duyệt.
- Dùng lại một đồng ý cho nhiều đơn: open mandate `max_orders` + trạng thái `USED`.
- Thu hồi delegation → mọi mandate `APPROVED` của nó chuyển `REVOKED` ngay.

## 8. Phương án đã cân nhắc
- Chỉ dùng `delegations` (hạn mức) không có mandate: không truy được đơn về một lần đồng ý cụ thể; không chặn được việc dùng một đồng ý nhiều lần.
- Ký JWT mandate đúng chuẩn AP2 ngay: tốn công cho một hệ thống một miền tin cậy; để lát 5.

## 9. Câu hỏi mở
- Chế độ 4 chỉ cho phép **COD** ở lát 2 vì chưa có phương thức thanh toán lưu sẵn; trả trước tự động cần "ví giả lập" ở payment-sim hoặc sandbox (lát 5).

## 10. Nguồn
[AP2 — Specification v0.2](https://ap2-protocol.org/ap2/specification/) 📗 · [PRODUCT_RESEARCH_2](../../PRODUCT_RESEARCH_2.md) Phần II (BCG, Accenture, Harris — đã đọc ở đợt research).
