# Kế hoạch tracking (Tracking Plan)

> Trạng thái: Draft · Ngày: 12/12/2026
> Nguồn: ARCHITECTURE_V2 mục 11; `EVENT_GUIDELINES.md`; PRODUCT_RESEARCH_2 Phần I (metric tree). Mọi event client đi qua `packages/tracking` → `tracking-ingest` → Kafka `track.*.v1` → Iceberg.

## Quy tắc
- Tên: `track.<object>.<action>.v1`, động từ quá khứ. Mọi event mang envelope đầy đủ, `session_id` bắt buộc.
- Không gửi dữ liệu cá nhân trực tiếp (email, SĐT, địa chỉ) trong event tracking.
- Envelope mang `anonymous_id` (cookie dài hạn) và `simulated` (true khi do simulator REES46 sinh). Thêm `surface` (`storefront|seller|ops`) khi seller và ops bắt đầu gửi event.
- Thêm/đổi event: sửa file này trước, rồi schema, rồi code.

## Danh mục event
| Event | Khi nào | Thuộc tính chính | Dùng cho |
|---|---|---|---|
| `track.page.viewed.v1` | Mở trang | `page`, `referrer` | Phễu, phiên |
| `track.search.submitted.v1` | Gửi tìm kiếm | `filters` (tên bộ lọc đang bật), `result_count`, `search_request_id`, `ranker_version`; KHÔNG gửi câu truy vấn, nối với `search.query.served.v1` (đã che PII) qua `search_request_id` | Chất lượng search |
| `track.search_result.clicked.v1` | Click kết quả | `search_request_id`, `product_id`, `position` | CTR, đánh giá ranker, interleaving |
| `track.recommendation.impressed.v1` | Khối gợi ý hiện trong khung nhìn | `slot`, `recommendation_id`, `product_ids`, `model_version` | CTR gợi ý |
| `track.recommendation.clicked.v1` | Click gợi ý | `recommendation_id`, `product_id`, `position` | |
| `track.product.viewed.v1` | Xem chi tiết | `product_id`, `source` (search/reco/browse/agent/direct; `browse` = trang chủ, danh mục) | |
| `track.cart_item.added.v1` | Thêm giỏ | `variant_id`, `quantity`, `source` | |
| `track.cart_item.removed.v1` | Bớt khỏi giỏ | `variant_id`, `quantity` | |
| `track.checkout.started.v1` | Vào checkout | `cart_value_cents`, `item_count` | Phễu |
| `track.agent_message.sent.v1` | Gửi tin cho agent | `conversation_id`, `mode` (KHÔNG gửi nội dung tin) | Mức dùng agent |
| `track.agent_approval.decided.v1` | Bấm Duyệt/Từ chối | `action_id`, `tool`, `decision` | Tin tưởng agent |
| `track.experiment.exposed.v1` | Thấy biến thể **của thí nghiệm chỉ ở giao diện** (màu, bố cục) | `experiment_id`, `variant` | Phân tích A/B |

**Exposure:** thí nghiệm do backend quyết định (ranker search, mô hình gợi ý) log `experiment.exposure.logged.v1` phía server lúc trả kết quả; thí nghiệm chỉ ở giao diện dùng `track.experiment.exposed.v1`. Một thí nghiệm chỉ dùng một trong hai (khai báo trong YAML thí nghiệm). Chi tiết: `docs/design/tracking-and-experiment.md`.

Event phía server (đơn hàng, thanh toán) **không** lặp lại ở client — lấy từ `order.*`, `payment.*` (nguồn sự thật).

## Metric tree (tóm tắt)
- **OEC:** doanh thu / người dùng (GMV per user) trong cửa sổ thí nghiệm.
- **Metric dẫn dắt:** tỉ lệ phiên có tìm kiếm thành công (có click trong 30s), CTR gợi ý, tỉ lệ thêm giỏ, chuyển đổi checkout.
- **Guardrail:** độ trễ p95 trang, tỉ lệ lỗi checkout, tỉ lệ hủy/đổi trả, chi phí LLM mỗi phiên, SRM.
- **Agent:** tỉ lệ duyệt/từ chối, tỉ lệ hoàn thành tác vụ, đơn do agent tạo bị hủy.
