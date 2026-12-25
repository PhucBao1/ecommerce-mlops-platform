# Design doc: ledger-and-payout

Trạng thái: Draft · Ngày: 24/12/2026 · Lát cắt: 3 · Service: payment-sim (sổ cái, trả tiền), cart-order (hoàn thành đơn), seller (Next.js)
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [ADR-0018](../architecture/adr/0018-double-entry-ledger.md), [returns](returns.md), [payment-sim](payment-sim.md), [checkout-saga](checkout-saga.md), [seller-center](seller-center.md), [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 3, 5, 8

## 1. Bối cảnh và phạm vi
Sau lát 1, hệ thống biết đơn đã trả tiền hay chưa, nhưng không trả lời được "tiền của đơn này đang ở đâu, bao nhiêu thuộc về người bán". Doc này thêm sổ cái, mốc hoàn thành đơn, phí sàn và trả tiền người bán. Mọi khoản tiền là **giả lập**, không nối ngân hàng.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** mọi dòng tiền là bút toán kép, không sửa được, tổng bằng 0; người bán thấy số dư đang giữ, có thể rút, đã rút; đối soát theo **số tiền**, không chỉ trạng thái.
- **Không phải:** tài khoản ngân hàng thật, thuế, hóa đơn, nhiều loại tiền, phí khác nhau theo ngành hàng.

## 3. Sản phẩm (lớp 1)
- Người mua: nút "Đã nhận được hàng" ở đơn đã giao. Không bấm thì đơn tự hoàn thành sau 4 ngày nếu không có yêu cầu trả.
- Người bán: trang **Doanh thu** với ba số (đang giữ, có thể rút, đã rút), danh sách theo đơn (tiền hàng, phí sàn, hoàn, thực nhận), nút rút tiền.
- Metric: thời gian từ giao tới hoàn thành; số lần sổ cái lệch với cổng thanh toán (mục tiêu 0).

## 4. Kỹ thuật (lớp 2)
### 4.1 Dữ liệu (`payment_db`)
| Bảng | Cột chính | Ràng buộc |
|---|---|---|
| `ledger_accounts` | `id`, `kind`, `owner_id` | UNIQUE (`kind`, `owner_id`) |
| `ledger_transactions` | `id`, `kind`, `reference`, `created_at` | UNIQUE (`kind`, `reference`): cùng một việc chỉ ghi một lần |
| `ledger_entries` | `transaction_id`, `account_id`, `amount_cents` (dương = ghi nợ, âm = ghi có) | Tổng theo `transaction_id` bằng 0, kiểm bằng constraint trigger lúc commit. Cả ba bảng sổ cái cấm `UPDATE`/`DELETE` bằng trigger |
| `refunds` | `id`, `payment_id`, `return_id` NULL, `seller_id` NULL, `amount_cents`, `status` | `return_id` UNIQUE. Tổng hoàn ≤ số đã trả, kiểm bằng CHECK trên `payments.refunded_cents` |
| `payouts` | `id`, `seller_id`, `amount_cents`, `status{SUCCEEDED\|FAILED}`, `requested_by` | Cổng giả lập trả lời ngay nên không có trạng thái chờ |
| `order_settlements` | `order_id`, `seller_id`, `gross_cents`, `fee_cents`, `fee_bps` (mức phí lúc tạo), `refunded_cents`, `status{HELD\|RELEASED\|CANCELLED}`, `completed_at`, `released_at` | Dựng từ event đơn hàng (`confirmed`, `cancelled`, `completed`); tới sai thứ tự vẫn đúng. Sản phẩm không có người bán ghi cho `house` (sàn tự bán) |

Loại tài khoản: `gateway` (tiền sàn đang có ở cổng), `held` (tiền giữ hộ, theo đơn), `seller` (phải trả người bán), `fee` (phí sàn thu được).

### 4.2 Bút toán
Ví dụ đơn $100, phí 5%, trả lại món $40:

| Việc | Ghi nợ | Ghi có |
|---|---|---|
| Khách trả tiền | `gateway` 100 | `held` 100 |
| Đơn hoàn thành | `held` 100 | `seller` 95, `fee` 5 |
| Hoàn tiền **trước** khi hoàn thành | `held` 40 | `gateway` 40 |
| Hoàn tiền **sau** khi hoàn thành | `seller` 38, `fee` 2 | `gateway` 40 |
| Người bán rút tiền | `seller` 95 | `gateway` 95 |

- Ghi sai thì ghi bút toán đảo, không sửa dòng cũ.
- Phí làm tròn xuống. Phí trả lại = phí của tổng ban đầu − phí của phần còn lại, nên trả nhiều lần cũng không lệch cent nào.
- Số dư người bán **có thể âm** khi hoàn tiền sau lúc đã rút. Khi âm thì chặn rút, đơn sau bù dần.
- COD: "khách trả tiền" ghi khi đơn `DELIVERED`.
- Ghi bút toán nằm cùng transaction với việc đổi trạng thái payment/refund/payout.

### 4.3 Hoàn thành đơn (cart-order)
Thêm `DELIVERED → COMPLETED`: người mua bấm, hoặc job sau `AUTO_COMPLETE_SECONDS` (mặc định 345600, tức 4 ngày, tính từ `orders.delivered_at`; 0 là tắt). Còn yêu cầu trả đang mở thì chưa hoàn thành. Phát `order.order.completed.v1`; payment-sim nhận và nhả tiền giữ. Đơn COD hoàn thành trước khi tiền được ghi nhận thì job `release-settlements` nhả sau.

### 4.4 API
| Service | Endpoint | Ghi chú |
|---|---|---|
| cart-order | `POST /v1/orders/{id}:complete` | Chủ đơn; `Idempotency-Key`; agent không được gọi thay |
| payment-sim | `GET /v1/seller/balance`, `GET /v1/seller/settlements`, `GET /v1/seller/payouts` | `seller_id` từ token; token agent bị từ chối (US-3.13 AC4) |
| payment-sim | `POST /v1/seller/payouts` | `Idempotency-Key`; khóa dòng tài khoản rồi mới kiểm số dư; chỉ người, không cho agent |
| payment-sim | `POST /v1/payments/{id}:refund` | Thêm `amount_cents`; bỏ trống là hoàn phần còn lại. Hoàn một phần, hoặc hoàn sau khi đơn hoàn thành, phải kèm `seller_id` |

### 4.5 Event
`order.order.completed.v1` (cart-order), `payment.refund.succeeded.v1`, `payment.payout.succeeded.v1` / `.failed.v1` (payment-sim). Tất cả qua outbox.

### 4.6 Đối soát mỗi giờ
1. Tổng mọi bút toán bằng 0.
2. Số dư `gateway` = tổng đã thu − đã hoàn − đã trả; từng payment khớp với sổ riêng của cổng (`simulated_gateway` giữ số tiền của nó). Cổng đã thu mà service chưa biết (mất IPN) thì chờ 30 phút mới báo.
3. Từng đơn: số tiền đã thu khớp tổng tiền hàng theo event đơn. Job `reconcile` của cart-order kiểm thêm với `orders.total_cents`.

4. Từng lệnh rút khớp với sổ của cổng.

Lệch thì cảnh báo và liệt kê đơn, **không** tự sửa.

### 4.7 Đơn cũ
Đơn tạo trước lát 3 không có bút toán. `python -m payment_sim.backfill_ledger` tạo bút toán từ payment đã thành công, `reference` theo mã payment nên chạy lại không ghi đôi. `payment-migrate` tự chạy lệnh này sau khi di trú.

## 5. ML/AI (lớp 3)
Không. Số dư âm và tỉ lệ hoàn theo người bán là đặc trưng cho fraud ở lát 4.

## 6. Vận hành (lớp 4)
- Metric: số dư theo loại tài khoản, số lệch đối soát, số người bán âm, payout lỗi. Cảnh báo `LedgerMismatch`, `LedgerReconcileStale`; runbook RB-12.
- Test bắt buộc: event trùng không ghi đôi; hai lệnh rút cùng lúc không rút quá số dư; chuỗi việc ngẫu nhiên (trả, hoàn, hoàn thành, rút) luôn có tổng bằng 0.

## 7. Bảo mật và quyền riêng tư
- Người bán chỉ thấy số dư của mình. Agent không xem được số dư và không rút được tiền.
- Sổ cái chỉ chứa mã đơn và mã người bán, không có tên hay địa chỉ.

## 8. Phương án đã cân nhắc
- Cột `balance` cập nhật tại chỗ: đơn giản nhưng không truy được vì sao ra số đó, lệch là không sửa nổi.
- Service `ledger` riêng: xem [ADR-0018](../architecture/adr/0018-double-entry-ledger.md).

## 9. Câu hỏi mở
- Mức phí sàn: 5% (`PLATFORM_FEE_BPS=500`), chốt 25/12/2026.
- Một đơn nhiều người bán: hoàn thành theo cả đơn. Muốn nhả tiền từng người bán thì phải tách kiện, chưa làm.

## 10. Nguồn
[Uber — sổ cái](https://www.uber.com/blog/ubers-payments-platform) 📗 · [Shopee — khi nào trả tiền người bán](https://banhang.shopee.vn/edu/article/10666) 📘 · [Stripe Connect — hoàn tiền và tranh chấp](https://docs.stripe.com/connect/marketplace/tasks/refunds-disputes) 📗 (hoàn một phần thì thu lại từ người bán theo tỉ lệ, sàn chịu phần không thu được). Mức phí, bảng tài khoản và cách làm tròn là lựa chọn của dự án.
