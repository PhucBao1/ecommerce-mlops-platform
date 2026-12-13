# ADR-0009: Checkout dùng saga điều phối + transactional outbox

Trạng thái: **Proposed** · Ngày: 12/12/2026
Liên quan: ARCHITECTURE_V2 mục 6–7; `EVENT_GUIDELINES.md`; ADR-0004

## Bối cảnh
Checkout chạm vào đơn hàng, tồn kho, thanh toán. Mỗi service sở hữu DB riêng nên không có transaction ACID chung; two-phase commit không phù hợp ([Saga](https://microservices.io/patterns/data/saga.html)).

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **Saga điều phối (orchestration)** — cart-order là bộ điều phối | Luồng nằm một chỗ, dễ theo dõi/debug | Bộ điều phối chứa nhiều logic |
| Saga dây chuyền (choreography) | Không có trung tâm | Luồng rải qua nhiều service, khó debug cho một người |
| Gộp đơn + kho + thanh toán vào một service, một transaction | Đơn giản nhất | Không phản ánh kiến trúc sàn thật; thanh toán cần tách để cắm cổng ngoài |

## Quyết định (đề xuất)
- **Saga điều phối** trong `cart-order`; tồn kho nằm cùng service (transaction cục bộ), thanh toán ở `payment-sim`.
- Bước bù: hết hàng → đơn `REJECTED`; thanh toán lỗi → nhả giữ hàng, đơn `CANCELLED`.
- **Transactional outbox** cho mọi event của cart-order và payment-sim: event được gửi khi và chỉ khi transaction commit; relay có thể gửi trùng nên consumer phải idempotent ([Outbox](https://microservices.io/patterns/data/transactional-outbox.html)).
- Biện pháp bù cho việc saga thiếu tính cô lập: giữ hàng có TTL, trạng thái trung gian, khóa lạc quan theo version.

## Hệ quả
- Cần bảng `outbox` + relay, bảng `processed_events` ở consumer (package `ecom_events`).
- Test tích hợp với Postgres/Kafka thật cho các nhánh lỗi (`TEST_STRATEGY.md`).
