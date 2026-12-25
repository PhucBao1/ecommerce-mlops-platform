# Design doc: seller-center

Trạng thái: Draft (đang làm; sản phẩm, giá, tồn kho, đơn của shop đã có code) · Ngày: 12/12/2026 · Lát cắt: 3 · Service: seller (Next.js), catalog (API ghi), cart-order (tồn kho, đơn của người bán), agent (persona seller)
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [PRFAQ_seller](../product/PRFAQ_seller.md), [PERSONAS](../product/PERSONAS.md) (P3), [catalog](catalog.md), [catalog-enrichment](catalog-enrichment.md), [demand-forecast](demand-forecast.md), [promotion-uplift](promotion-uplift.md), [agent-v2](agent-v2.md), [PRODUCT_RESEARCH mục 8.2](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Người bán (P3) cần đăng sản phẩm, quản lý tồn kho, xem đơn, đặt giá/khuyến mãi. Lát 1–2 chỉ có API đọc cho catalog và tồn kho do hệ thống nạp. Lát 3 thêm mặt tiền `seller` và agent người bán.
Bài học ngành dùng cho doc này (đã tóm trong PRODUCT_RESEARCH 8.2): trợ lý người bán của Amazon chủ động theo dõi và lập kế hoạch nhưng chỉ hành động sau khi người bán duyệt; Shopify Sidekick khuyên giữ số tool nhỏ (0–20 dễ debug), dùng chỉ dẫn đúng lúc thay vì system prompt phình to, và tránh multi-agent sớm.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** người bán tự quản lý sản phẩm/tồn kho/đơn của mình; agent đề xuất (mô tả, nhập hàng, giảm giá, khuyến mãi) và **mọi thay đổi cần người bán duyệt**; mọi thay đổi có nhật ký.
- **Không phải:** nhiều nhân viên trong một shop với phân quyền chi tiết; rút tiền về ngân hàng thật, thuế, hóa đơn.

## 3. Sản phẩm (lớp 1)
| Trang | Nội dung |
|---|---|
| Tổng quan | Doanh thu 7/30 ngày, đơn chờ xử lý, cảnh báo sắp hết hàng (từ forecast), sản phẩm chất lượng listing thấp |
| Sản phẩm | Danh sách, tạo/sửa; khi tạo: gợi ý thuộc tính và mô tả (enrichment), người bán sửa rồi lưu |
| Tồn kho | Số tồn, đã giữ, dự báo 14 ngày (khoảng p10–p90), đề xuất nhập hàng |
| Đơn hàng | Đơn có sản phẩm của shop; xác nhận giao (giả lập vận chuyển) |
| Doanh thu | Tiền đang giữ, có thể rút, đã rút; chi tiết theo đơn; rút tiền ([ledger-and-payout](ledger-and-payout.md)) |
| Trả hàng | Hàng đợi yêu cầu trả, hạn 2 ngày ([returns](returns.md)) |
| Khuyến mãi | Tạo mã giảm giá; đề xuất nhắm khách theo uplift (promotion-uplift) |
| Trợ lý | Khung agent persona seller với thẻ duyệt |
Metric (PRFAQ_seller): thời gian đăng một sản phẩm, tỉ lệ đề xuất được chấp nhận không sửa, tỉ lệ ngày hết hàng.

## 4. Kỹ thuật (lớp 2)
### 4.1 API ghi mới
| Service | Endpoint | Ghi chú |
|---|---|---|
| catalog | `GET /v1/seller/products`, `GET /v1/seller/products/{id}` | Sản phẩm của shop, gồm nháp và đã ẩn |
| catalog | `POST /v1/seller/products` (Idempotency-Key), `PATCH /v1/seller/products/{id}`, `POST /v1/seller/products/{id}:publish`, `:archive` | `seller_id` từ token; sản phẩm shop khác trả 404. Tạo ra bản nháp (`DRAFT`), đăng thành `ACTIVE`, ẩn thành `HIDDEN`. `revision` cho khóa lạc quan (không dùng `version` vì nó tăng cả khi có đánh giá mới). Phát `catalog.product.upserted.v1` |
| catalog | `PATCH /v1/seller/variants/{id}/price` | Giới hạn đổi giá mỗi lần ±50% (A11), trừ bản nháp; ghi `price_history` |
| catalog | `GET /v1/seller/changes`, `POST /v1/seller/changes/{id}:undo` | Lịch sử và hoàn tác; token agent không hoàn tác được |
| catalog | `GET /v1/internal/variants?ids=` | Biến thể thuộc shop nào; chỉ `svc-cart-order` |
| cart-order | `GET /v1/seller/stock?variant_ids=`, `POST /v1/seller/stock/{variant_id}:adjust`, `GET /v1/seller/stock/adjustments` | Idempotency-Key; lý do (`restock`, `correction`, `damaged`); không bớt xuống dưới số đang giữ cho đơn; phát `inventory.stock.adjusted.v1`. Biến thể thuộc shop nào: hỏi catalog |
| cart-order | `GET /v1/seller/orders`, `GET /v1/seller/orders/{id}`, `POST /v1/seller/orders/{id}:ship` | Chỉ đơn đã xác nhận có sản phẩm của shop, và chỉ phần hàng của shop. Agent không thấy địa chỉ, không bấm gửi thay |
| cart-order | `GET /v1/seller/sales?days=` | Doanh số theo ngày (UTC) và theo sản phẩm, bỏ đơn hủy |
| cart-order | `POST /v1/seller/coupons` | Xem promotion-uplift |
Mọi endpoint `/v1/seller/*` yêu cầu vai trò `seller`; agent persona seller dùng token exchange với client `agent-seller`, scope `seller:catalog:write`, `seller:inventory:write`, `seller:price:write`, `seller:promotion:write`.

**Đơn nhiều shop:** bảng `shipments(order_id, seller_id, amount_cents, shipped_at)`, một dòng mỗi shop, tạo khi đơn `CONFIRMED`. Mỗi shop gửi phần của mình; đơn thành `SHIPPED` khi mọi shop đã gửi. Từ lúc một shop đã gửi, khách không hủy đơn được nữa. Bản demo: job tự gửi hàng thay cho mọi shop, trừ các shop trong `MANUAL_SHIP_SELLERS` (có người bán thật thao tác); đơn của khách mô phỏng vẫn tự gửi.

### 4.2 Agent persona seller
Cùng khung agent-v2 (đồ thị, duyệt phía server, stream). Bộ tool (≤ 15):

| Tool | Nguồn | Loại |
|---|---|---|
| `sales_summary(period)`, `slow_movers()` | `GET /v1/seller/sales` của cart-order (dbt Gold còn là model cũ; data mirror để lát 4) | đọc |
| `forecast_demand(product)`, `reorder_suggestion(product)` | demand-forecast | đọc |
| `listing_quality(product)`, `suggest_attributes(product)` | catalog-enrichment | đọc |
| `suggest_markdown(product)` | forecast + quy tắc giá | đọc |
| `suggest_coupon_targeting(budget)` | promotion-uplift | đọc |
| `review_insights(product)` | review (+ fraud lát 4) | đọc |
| `update_product`, `adjust_stock`, `set_price`, `create_coupon` | API mục 4.1 | ghi — **luôn duyệt** |
Người bán không có 4 chế độ như người mua: agent seller luôn ở chế độ "đề xuất + duyệt từng hành động" (tương đương chế độ 2). Chỉ dẫn chi tiết cho từng tool trả kèm kết quả tool (JIT), không nhồi vào system prompt.

### 4.3 Nhật ký thay đổi
Tồn kho ghi ở `stock_adjustments` (cart-order). Sản phẩm và giá ghi ở `seller_audit_log` (catalog): ai (`actor` user/agent), cái gì, trước/sau (chỉ trường đã đổi). Trang "Lịch sử thay đổi" cho người bán, có hoàn tác cho giá, thông tin sản phẩm và ẩn/hiện. Hoàn tác không áp giới hạn ±50% (giá đã từng dùng), bị chặn nếu thông tin đó đã đổi tiếp sau đấy, và mỗi thay đổi chỉ hoàn tác một lần. Không hoàn tác được: tạo mới, đăng lần đầu.

Sản phẩm người bán đã sửa thì `catalog-import` không ghi đè nữa. Ảnh chỉ nhận link https trên máy chủ ảnh được phép (`IMAGE_HOSTS`), vì link tùy ý có thể dùng để theo dõi khách.

## 5. ML/AI (lớp 3)
Dùng kết quả của 3 doc ML (enrichment, forecast, uplift); eval persona seller theo khung agent-eval với tác vụ người bán (đổi giá đúng món, không vượt giới hạn, không đổi khi chưa duyệt) và người bán mô phỏng.

## 6. Vận hành (lớp 4)
- App `seller` theo frontend-foundation; route `seller.localhost`.
- Metric: đề xuất của agent theo loại và tỉ lệ duyệt; đổi giá bị chặn bởi giới hạn ±50%.

## 7. Bảo mật và quyền riêng tư
- C9 (buyer gọi API seller), A11 (agent đổi giá hàng loạt sai): vai trò + `seller_id` + giới hạn biên độ + duyệt + hoàn tác.
- Người bán thấy tên người nhận và địa chỉ của đơn **chỉ** để giao hàng; không thấy email, lịch sử mua khác của khách.

## 8. Phương án đã cân nhắc
- Nhiều agent con (giá, tồn kho, nội dung) điều phối bởi một agent chính: loại ở lát 3 theo khuyến nghị tránh multi-agent sớm.

## 9. Câu hỏi mở
- Không còn. Tài khoản demo `seller1`, `seller2`, `seller3` gắn với UGREEN, OXO, JETech; các store khác không đăng nhập được.

## 10. Nguồn
[PRODUCT_RESEARCH mục 8.2](../../PRODUCT_RESEARCH.md) (Amazon Seller Assistant, Shopify Sidekick — đã đọc ở đợt research).
