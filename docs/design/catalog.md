# Design doc: catalog

Trạng thái: Implemented (lát 1) · Ngày: 12/12/2026 · Lát cắt: 1 · Service: catalog
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [data-foundation](data-foundation.md), [search](search.md), [checkout-saga](checkout-saga.md), [API_GUIDELINES](../architecture/API_GUIDELINES.md), [EVENT_GUIDELINES](../architecture/EVENT_GUIDELINES.md), [ADR-0008](../architecture/adr/0008-postgres-single-instance-db-per-service.md)

## 1. Bối cảnh và phạm vi
- Hiện không có service catalog: agent đọc `item_lookup.parquet`, recsys đọc parquet cùng loại, Streamlit hiển thị từ API recsys.
- Dữ liệu nguồn (ADR-0012): tập con 20.000 sản phẩm Amazon Reviews 2023 (`silver.catalog_subset`, nội dung tiếng Anh — ADR-0015, xem [data-foundation](data-foundation.md)). Mỗi sản phẩm là một `parent_asin`, có danh mục phân cấp, `details` (thuộc tính), `store`, `bought_together`, ảnh.
- Phạm vi lát 1: đọc sản phẩm/danh mục cho storefront, agent, search, recsys; nạp từ Silver. Ghi từ người bán ở lát 3.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** nguồn sự thật duy nhất về sản phẩm, giá bán, danh mục, người bán; phát `catalog.product.upserted.v1` để search/recsys/agent đồng bộ; bỏ việc đọc parquet trực tiếp.
- **Không phải:** tồn kho (thuộc cart-order), khuyến mãi phức tạp, đa ngôn ngữ.

## 3. Sản phẩm (lớp 1)
Trang danh mục, trang chi tiết sản phẩm (PDP) và thẻ sản phẩm dùng dữ liệu từ đây. Metric liên quan: độ đầy đủ thuộc tính (tỉ lệ sản phẩm có ≥ 5 thuộc tính chuẩn) — đầu vào cho enrichment ở lát 3.

## 4. Kỹ thuật (lớp 2)

### 4.1 Mô hình dữ liệu (`catalog_db`)
| Bảng | Cột chính | Ghi chú |
|---|---|---|
| `categories` | `id`, `parent_id`, `name`, `name_vi` (NULL được, nhãn viết tay), `slug`, `path` | Cây danh mục từ `categories` phân cấp của Amazon, cắt tối đa 3 cấp |
| `sellers` | `id`, `name`, `logo_url`, `status` | Từ trường `store` của Amazon; lát 3 gắn tài khoản Keycloak (`seller_id`) |
| `products` | `id` (`prd_…`), `source_id` (`parent_asin`), `seller_id`, `category_id`, `brand`, `title`, `features[]`, `description`, `rating_avg`, `rating_count`, `released_on`, `status{DRAFT|ACTIVE|HIDDEN}`, `content_hash`, `version`, `revision` | Tiếng Anh gốc (ADR-0015) |
| `variants` | `id` (`var_…`), `product_id`, `sku`, `price_cents`, `list_price_cents`, `attributes jsonb` | Lát 1: **một variant mặc định** mỗi sản phẩm |
| `product_attributes` | `product_id`, `key`, `value`, `source{dataset|seller|enrichment}`, `confidence` | Từ `details` của Amazon, giữ khóa gốc; `source` dùng cho enrichment lát 3 |
| `product_images` | `product_id`, `url`, `position` | URL ảnh gốc của Amazon; ảnh vị trí 0 là thumbnail |
| `outbox` | theo [events-and-outbox](events-and-outbox.md) | |

Giá là **số nguyên cent USD**, lấy thẳng từ giá Amazon, không quy đổi ([ADR-0013](../architecture/adr/0013-money-in-usd.md)). `version` tăng mỗi lần sửa → khóa lạc quan và giúp consumer bỏ event cũ.

### 4.2 Nạp dữ liệu
Job `catalog-import` (`make seed`) đọc `data/dev/catalog_subset.parquet` do `make sample` sinh ra ([ADR-0016](../architecture/adr/0016-dev-sample-built-locally.md); trên AWS là `silver.catalog_subset`, cùng cột) → upsert theo `source_id` (`parent_asin`), mỗi sản phẩm thay đổi ghi một event vào outbox; `content_hash` không đổi thì bỏ qua (không tăng `version`, không phát event). Điểm sao chỉ lấy từ Amazon ở lần nạp đầu (mục 4.5). `details` → `product_attributes(source=dataset)`. Amazon không có tồn kho → **tồn kho ban đầu sinh mô phỏng** theo độ phổ biến (`rating_number`) và xuất file cho cart-order nạp — catalog không giữ tồn kho. Một variant mặc định mỗi sản phẩm (metadata Amazon chỉ có ở mức `parent_asin`).

### 4.3 API (đọc, lát 1)
| Endpoint | Mô tả |
|---|---|
| `GET /v1/products/{id}` | Chi tiết + variants + thuộc tính + ảnh |
| `GET /v1/products?ids=a,b,c` | Lấy theo lô (tối đa 100) — cho search, recsys, giỏ hàng |
| `GET /v1/categories` , `GET /v1/categories/{id}/products?page_token=` | Duyệt danh mục, sắp xếp `popular|price_asc|price_desc|newest` |
| `GET /v1/variants/{id}/price` | Giá hiện tại của một biến thể |
| `GET /v1/variants?ids=a,b,c` | Giá, tên, ảnh theo lô (tối đa 100) — cart-order gọi cho giỏ hàng và lúc checkout |

API ghi của người bán (lát 3): [seller-center](seller-center.md) 4.1.

Tìm kiếm **không** ở đây (service `search`).

### 4.4 Event
`catalog.product.upserted.v1`: payload gồm bản chụp đủ để consumer không phải gọi lại (title, brand, category path, giá variant mặc định, thuộc tính chính, `version`, `status`). Consumer: search (index), recsys (bảng item), agent (RAG sản phẩm).

### 4.5 Điểm sao (rating)
Lát 1 nạp `rating_avg/count` từ `average_rating`, `rating_number` của Amazon. Khi review service có review mới, catalog tiêu thụ `review.review.submitted.v1` và cập nhật lại (consumer idempotent, group `catalog-ratings`). Cột `rating_sum` giữ tổng sao để cộng dồn không lệch do làm tròn.

## 5. ML/AI (lớp 3)
`product_attributes.source/confidence` là chỗ [enrichment](catalog-enrichment.md) (lát 3) ghi thuộc tính đã đạt ngưỡng, qua `POST /v1/internal/products/{id}/attributes`: chỉ thêm khóa còn thiếu, bỏ qua sản phẩm người bán đã sửa. Service mới cần dựng bản chụp thì chạy `python -m catalog.republish` (phát lại event, `version` giữ nguyên).

## 6. Vận hành (lớp 4)
- SLO trang sản phẩm p95 < 1 s (SLO.md) → cache Redis cho `GET /v1/products/{id}` (TTL 60 s, xóa khi có event upsert).
- Dashboard: số sản phẩm theo trạng thái, độ trễ import.

## 7. Bảo mật và quyền riêng tư
- API đọc công khai qua BFF; ghi (lát 3) cần `seller` + `seller_id` trùng.
- **Ảnh sản phẩm:** dùng URL ảnh của Amazon. Hiển thị lại ảnh của bên khác trên trang công khai có thể vi phạm điều khoản → chỉ dùng cho demo cục bộ/riêng tư; nếu công khai thì dùng ảnh placeholder.

## 8. Phương án đã cân nhắc
- Gộp catalog và search vào một service: loại — search có vòng đời index và đánh giá riêng.
- Giữ parquet cho agent/recsys: loại — dữ liệu lệch nhau giữa các service.

## 9. Câu hỏi mở
- Có tạo biến thể từ các `asin` con xuất hiện trong review không? Đề xuất: chưa — metadata Amazon chỉ ở mức `parent_asin`, không có giá/thuộc tính riêng cho biến thể; một variant đủ cho checkout.

## 10. Nguồn
[ADR-0012](../architecture/adr/0012-data-sources-amazon-rees46-vispam.md), [data-foundation](data-foundation.md) · Code: `agent_api/tools.py` (đọc `item_lookup.parquet` — sẽ thay).
