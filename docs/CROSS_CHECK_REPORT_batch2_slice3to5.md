# Báo cáo đối chiếu — Đợt 2, lát cắt 3–5

> Trạng thái: Final · Ngày: 12/12/2026 · Phạm vi: 10 design doc lát 3–5, `CLAUDE.md`, các tài liệu bị ảnh hưởng (79 file)

## 1. Đã làm trước khi viết
| Design doc | Code đọc lại | Nguồn đọc mới |
|---|---|---|
| seller-center | — | PRODUCT_RESEARCH 8.2 (đọc lại) |
| catalog-enrichment | crawler (`all_specs`), `eval_dataset.py` | PRODUCT_RESEARCH 4 |
| demand-forecast | — | Model card Chronos-2 (Hugging Face) |
| promotion-uplift | — | CausalML (tổng quan + validation), UpliftBench 2026 |
| fraud-detection | — | PRODUCT_RESEARCH 5 |
| data-agent | `profiles.yml`, `docker-compose.infra.yml`, `_core__models.yml` | DuckDB Iceberg (catalogs, overview), duckdb-iceberg |
| ops-console | — | — |
| k8s-migration | `k8s/recsys-api/*`, `docker_build.yml` | k3s requirements, resource profiling |
| payment-sandbox | — | **Tài liệu chính thức VNPay sandbox** (Thanh toán PAY) |
| external-agent-api | `recsys_api/mcp_server.py` | Đặc tả MCP authorization (draft, 2025-06-18), hướng dẫn MCP, MCP Python SDK |

## 2. Phát hiện từ code và nguồn
| # | Phát hiện | Xử lý |
|---|---|---|
| F21 | dbt chạy trên Spark Thrift `auth: NONE`; catalog Iceberg là JDBC trên Postgres, mật khẩu mặc định trong compose | Nợ T5; data agent không chạy SQL trên Spark |
| F22 | DuckDB chỉ gắn được REST catalog (S3/S3 Tables/GCS) hoặc đọc thẳng metadata; **không hỗ trợ catalog JDBC** hiện tại | data-agent chọn bản sao Gold sang Postgres chỉ đọc |
| F23 | `dim_customer` ở Gold chứa `customer_name` thật | Nợ T6; DATA_PRIVACY, data-foundation, data-agent |
| F24 | `mcp_server.py` chạy stdio, không xác thực, nhận `customer_id` từ tham số | external-agent-api: HTTP + OAuth theo đặc tả MCP |
| F25 | Tài liệu VNPay chính thức xác nhận các điểm payment-sim dựa trên blog, thêm mã `RspCode` và cơ chế gửi lại 10 lần / 5 phút; IPN gọi bằng **GET** | payment-sandbox; cập nhật payment-sim |
| F26 | CI đã quét Trivy (IaC, Dockerfile, image) — TEST_STRATEGY chưa ghi | Cập nhật TEST_STRATEGY |
| F27 | Manifest k8s của recsys dùng cổng 8000, compose publish 8001 | Câu hỏi mở trong k8s-migration |
| F28 | Chronos-2: Apache-2.0, chạy được CPU; model card ghi số tham số không nhất quán (0,1B / 120M) | Ghi nguyên trạng trong demand-forecast |

## 3. Mâu thuẫn tìm được và cách giải
| # | Mâu thuẫn | Giữa | Quyết định |
|---|---|---|---|
| M30 | Sentiment tiêu thụ `review.review.submitted.v1` (review, EVENT_GUIDELINES) nhưng fraud cần chặn review rủi ro **trước** sentiment | fraud-detection ↔ review, EVENT_GUIDELINES | Từ lát 4 sentiment chuyển sang `review.review.moderated.v1`; ghi rõ mốc chuyển trong cả hai tài liệu |
| M31 | Event mới chưa đăng ký: `inventory.stock.adjusted.v1`, `promotion.coupon.granted/redeemed.v1`; domain `promotion` chưa có | seller-center, promotion-uplift ↔ EVENT_GUIDELINES | Thêm domain và event; thêm `promotion` vào script kiểm tra |
| M32 | Service mới `mcp-gateway` không có trong kiến trúc và bảng phủ ROADMAP | external-agent-api ↔ ARCHITECTURE_V2, ROADMAP | Thêm vào cả hai |
| M33 | payment-sim ghi "chưa đọc tài liệu VNPay chính thức" | payment-sim ↔ payment-sandbox | Cập nhật: đã đọc, trỏ sang payment-sandbox |
| M34 | SLO thiếu cho thông báo bắt buộc (notification ghi ≤ 10 s) và chấm rủi ro review (fraud ghi ≤ 5 s) | notification, fraud-detection ↔ SLO.md | Thêm hai dòng SLO |
| M35 | THREAT_MODEL_agent chưa có đe dọa từ agent bên ngoài | external-agent-api ↔ THREAT_MODEL_agent | Thêm A14 |
| M36 | GLOSSARY thiếu coupon, uplift, workspace, gold mirror | các doc lát 3–4 ↔ GLOSSARY | Thêm nhóm "Khuyến mãi & mô hình" |

## 4. Kiểm tra tự động
`python scripts/check_docs.py --require-slices 0,1,2,3,4,5`

| Lần chạy | Kết quả |
|---|---|
| Sau khi viết 10 doc (đã thêm domain `promotion` vào script) | 3 lỗi: 3 event chưa đăng ký (M31) |
| Sau khi sửa | 79 file · **0 lỗi** |

## 5. Khoảng trống còn lại (toàn dự án)
- ROADMAP lát 5 nhắc "model nền tảng cho recsys" nhưng **chưa có design doc** — để khi tới lát 5.
- Các chỗ ghi *kiểm khi làm* / *chưa research* trong design doc (CLAUDE.md hướng dẫn Claude Code tìm và xác minh).
- Tài liệu VNPay về truy vấn/hoàn tiền, cấu hình Dynamic Client Registration của Keycloak, External Secrets trên k3s, cổng recsys — chưa kiểm.
- ADR-0005, 0006, 0007, 0008, 0009, 0010, 0011 vẫn **Proposed**: chuyển Accepted sau spike ở lát 0.
- Mọi số liệu ML (forecast, uplift, fraud, recsys) sẽ trên dữ liệu mô phỏng/ánh xạ/chèn — phải ghi rõ trong báo cáo, luận văn.
