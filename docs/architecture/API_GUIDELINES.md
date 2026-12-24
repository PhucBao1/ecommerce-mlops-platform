# Chuẩn API (API Guidelines)

> Trạng thái: Draft · Ngày: 12/12/2026 · Áp dụng cho: mọi service FastAPI mới và khi sửa service cũ
> Cảm hứng: cách Google duy trì bộ hướng dẫn API ngắn gọn dạng Markdown làm nguồn sự thật ([AIP-1](https://google.aip.dev/1)). Idempotency theo [Stripe](https://docs.stripe.com/api/idempotent_requests). Thuật ngữ theo `GLOSSARY.md`.

## 1. Nguyên tắc
1. **Hướng tài nguyên:** URL là danh từ số nhiều (`/v1/orders`), hành động là phương thức HTTP.
2. **OpenAPI là hợp đồng:** sinh tự động từ FastAPI, commit vào `docs/reference/openapi/<service>.json` mỗi lần đổi; frontend sinh client TypeScript từ đây.
3. **Không phá vỡ tương thích trong cùng phiên bản:** chỉ thêm trường tùy chọn, không đổi nghĩa/xóa trường. Thay đổi phá vỡ → `/v2`.
4. **Danh tính lấy từ token, không từ body.** Không bao giờ nhận `customer_id`/`user_id` của người gọi trong body (sửa lỗ hổng hiện tại của `agent_api`, xem ARCHITECTURE_V2 mục 1).

## 2. Đường dẫn & phương thức
| Thao tác | Phương thức | Ví dụ |
|---|---|---|
| Lấy một | `GET` | `GET /v1/products/{product_id}` |
| Liệt kê | `GET` | `GET /v1/products?category_id=..&page_token=..` |
| Tạo | `POST` | `POST /v1/orders` |
| Cập nhật một phần | `PATCH` | `PATCH /v1/carts/me/items/{variant_id}` |
| Xóa | `DELETE` | `DELETE /v1/carts/me/items/{variant_id}` |
| Hành động không phải CRUD | `POST /…:verb` | `POST /v1/orders/{order_id}:cancel`, `POST /v1/checkout` |

- `me` thay cho ID của chính người gọi: `/v1/carts/me`, `/v1/users/me/delegations`.
- Tên trường JSON: `snake_case`. ID dạng chuỗi, có tiền tố loại: `prd_…`, `var_…`, `ord_…`, `pay_…` (dễ đọc log).
- Tiền: số nguyên **cent USD** (`amount_cents: 15900`, kèm `"currency": "USD"`), không dùng float ([ADR-0013](adr/0013-money-in-usd.md)). Thời gian: ISO-8601 UTC (`2026-12-12T08:00:00Z`).

## 3. Phân trang
- Dạng con trỏ: tham số `page_size` (mặc định 20, tối đa 100) và `page_token`; phản hồi có `next_page_token` (rỗng khi hết).
- Không dùng offset cho bảng lớn.

## 4. Lỗi
Định dạng thống nhất (theo tinh thần RFC 9457 Problem Details):
```json
{
  "type": "https://errors.ecom.local/out-of-stock",
  "title": "Out of stock",
  "status": 409,
  "code": "OUT_OF_STOCK",
  "detail": "Biến thể var_123 chỉ còn 1",
  "trace_id": "4bf92f35...",
  "errors": [{"field": "items[0].quantity", "code": "MAX_EXCEEDED"}]
}
```
| HTTP | Khi nào |
|---|---|
| 400 | Dữ liệu sai định dạng |
| 401 | Thiếu/sai token |
| 403 | Có token nhưng không đủ quyền/phạm vi (kể cả agent vượt chế độ ủy quyền) |
| 404 | Không tìm thấy (hoặc không được phép biết là có) |
| 409 | Xung đột trạng thái (hết hàng, đơn đã hủy, idempotency key dùng với tham số khác) |
| 422 | Hợp lệ về định dạng nhưng vi phạm luật nghiệp vụ |
| 429 | Vượt rate limit |
| 503 | Phụ thuộc tạm không sẵn sàng (kèm `Retry-After`) |

## 5. Idempotency
- Bắt buộc header `Idempotency-Key` (UUID v4) cho `POST` tạo/đổi tiền hoặc hàng: `/v1/checkout`, `/v1/payments`, `/v1/orders/{id}:cancel`, `/v1/returns`, trừ/giữ kho.
- `POST /v1/carts/me/items` bắt buộc khóa với token agent (agent gọi lại khi không rõ kết quả, mà thêm hàng là cộng dồn); khách bấm trên trang thì tùy chọn.
- Server lưu mã trạng thái + body của lần đầu (24 giờ); gọi lại cùng khóa trả nguyên kết quả cũ; khác tham số → 409 `IDEMPOTENCY_KEY_REUSED`. Không dùng dữ liệu cá nhân làm khóa.
- `GET`, `DELETE` không cần (đã idempotent).

## 6. Bảo mật
- `Authorization: Bearer <JWT>` do IdP cấp (ADR-0005). Service xác minh chữ ký qua JWKS, kiểm `aud`, `exp`, vai trò và **scope**.
- Token của agent do Keycloak cấp qua token exchange chuẩn: `sub` = user, `azp` = client của agent (`agent-buyer`…), scope hẹp (`cart:write`, `checkout:request`, `order:read`…), audience một service. Chế độ ủy quyền **không** nằm trong token: endpoint ghi kiểm scope trong token **và** tra chế độ/hạn mức ở `identity` (`ecom_common.delegation.require_delegation`). Chi tiết: `docs/design/identity-and-auth.md`.
- **Ngoại lệ duy nhất không dùng JWT:** callback từ cổng thanh toán (`POST /v1/providers/{name}/ipn`) — bắt buộc kiểm chữ ký HMAC và số tiền thay cho JWT (design doc `payment-sim`).
- Rate limit ở gateway (ADR-0006) và theo user ở service khi cần.

## 7. Quan sát
- Nhận/lan truyền `traceparent` (W3C); trả `X-Trace-ID` trong phản hồi.
- Mỗi endpoint có metric Prometheus: số request, độ trễ (histogram), mã lỗi.
- `GET /health` (sống) và `GET /ready` (sẵn sàng phụ thuộc) cho mọi service.

## 8. Checklist review API
- [ ] Đường dẫn danh từ số nhiều, có `/v1`
- [ ] Không nhận ID người gọi trong body
- [ ] Phân trang con trỏ cho danh sách
- [ ] Lỗi theo định dạng mục 4
- [ ] `Idempotency-Key` cho POST chạm tiền/hàng
- [ ] Scope + mode được kiểm ở server
- [ ] OpenAPI đã cập nhật trong `docs/reference/openapi/`
