# Báo cáo đối chiếu — Đợt 2, lát cắt 1

> Trạng thái: Final · Ngày: 12/12/2026 · Phạm vi: 9 design doc lát 1 + các tài liệu bị ảnh hưởng (62 file)

## 1. Đã làm trước khi viết
| Design doc | Code đọc lại | Nguồn đọc |
|---|---|---|
| data-foundation-rees46 | `crawler/spiders/main.py`, `crawler/schemas.py`, `crawler/README.md`, dbt staging, `recsys_api/loaders.py` | Mô tả cột REES46 (YDB, EDA), trang Kaggle (đợt trước) |
| catalog | crawler, `stg_products.sql`, `agent_api/tools.py` | — |
| search | `agent_api/tools.py`, `rag.py` | PostgreSQL unaccent, Supabase/DigitalOcean hybrid search, bài FTS tiếng Việt |
| checkout-saga | — | microservices.io, Stripe (đợt trước) |
| payment-sim | — | Hướng dẫn tích hợp VNPay của cộng đồng (chưa đọc tài liệu chính thức VNPay) |
| review | producer/consumer streaming, `schemas.py`, `stg_comments.sql` | — |
| tracking-and-experiment | `recsys_api/main.py`, README, `gold_ab_test_results.sql` | PRODUCT_RESEARCH_2 |
| recsys-v2 | `recsys_api/main.py`, `loaders.py`, README | — |
| storefront-ui | — | Baymard (3 bài) |

## 2. Phát hiện từ code
| # | Phát hiện | Xử lý |
|---|---|---|
| F7 | Review Tiki crawl chứa **tên thật** (`customer_name`) | Bỏ ở Silver; DATA_PRIVACY, review, data-foundation |
| F8 | Mật khẩu MinIO viết cứng trong crawler | SECRETS_AND_ACCESS, data-foundation mục 6 |
| F9 | Recsys train trên người viết review → dữ liệu rất thưa | Train lại trên REES46 đã ánh xạ (recsys-v2) |
| F10 | `recsys_api/README.md` ghi `diversity_limit` 2/3, code là 4/5 | Ghi nhận; sửa README khi chuyển A/B (tracking-and-experiment 4.6) |
| F11 | `gold_ab_test_results` dùng lượt gợi ý làm mẫu số, không kiểm SRM | Thay bằng `gold_experiment_results` theo unit |
| F12 | Tiki chỉ có một SKU mỗi sản phẩm, danh mục một cấp | catalog: một variant mặc định, cây 2 cấp |

## 3. Mâu thuẫn tìm được và cách giải
| # | Mâu thuẫn | Giữa | Quyết định |
|---|---|---|---|
| M14 | REES46 "replay vào Kafka dưới dạng `track.*`" vs backfill Iceberg + simulator gọi API | ARCHITECTURE_V2 mục 13, GLOSSARY ↔ data-foundation | Theo design doc: mua hàng không biểu diễn được bằng event tracking, và phát hàng chục triệu event cũ qua Kafka sẽ kích hoạt consumer nghiệp vụ. Sửa kiến trúc, GLOSSARY (thêm backfill, simulator; "replay" chỉ còn nghĩa DLQ) |
| M15 | Trạng thái đơn thiếu `AWAITING_PAYMENT` | GLOSSARY ↔ checkout-saga | Thêm vào GLOSSARY |
| M16 | Exposure phía client (`track.experiment.exposed.v1`) vs phía server (`experiment.exposure.logged.v1`) | TRACKING_PLAN ↔ tracking-and-experiment | Quy tắc: backend quyết định → server log; chỉ giao diện → client log; mỗi thí nghiệm một loại |
| M17 | Review cần đọc đơn của user khác để kiểm "đã mua", nhưng API đơn chỉ cho chủ đơn | review ↔ checkout-saga | Thêm endpoint nội bộ cho service account |
| M18 | IPN thanh toán không có JWT, trái API_GUIDELINES mục 6 | payment-sim ↔ API_GUIDELINES | Ghi ngoại lệ duy nhất vào API_GUIDELINES |
| M19 | Danh sách consumer thiếu catalog (điểm sao), search/recsys (tồn kho) | EVENT_GUIDELINES ↔ catalog, search, recsys | Cập nhật danh mục event |
| M20 | Thiếu ca test IPN trùng/mất và tranh mua | TEST_STRATEGY ↔ payment-sim, checkout-saga | Thêm 3 ca bắt buộc |
| M21 | Guest checkout: Baymard khuyên nên có; kiến trúc buộc đăng nhập | storefront-ui ↔ nghiên cứu | **Giữ đăng nhập ở lát 1, ghi rõ là đánh đổi ngược khuyến nghị**, đưa vào backlog và làm ứng viên A/B đầu tiên |

## 4. Kiểm tra tự động
`python scripts/check_docs.py --require-slices 0,1`

| Lần chạy | Kết quả |
|---|---|
| Lần đầu sau khi viết | 1 lỗi: storefront-ui viết tắt tên event (`search.submitted` thiếu tiền tố `track.` và phiên bản) → sửa thành tên đầy đủ |
| Sau khi sửa | 62 file · **0 lỗi** |

## 5. Còn chưa kiểm được
- Tài liệu chính thức VNPay (cần đăng ký sandbox) — đối chiếu ở lát 5.
- Số chiều embedding tiếng Việt, cách lọc + HNSW thiếu kết quả, hiệu quả `phraseto_tsquery` — đo khi làm search.
- Giấy phép REES46 và điều khoản dùng ảnh Tiki — kiểm trước khi demo công khai.
- Ánh xạ REES46 → Tiki là đề xuất riêng của tôi, chưa có tài liệu nào xác nhận; độ tin cậy phụ thuộc kết quả kiểm tra phân phối (data-foundation mục 4.3).
