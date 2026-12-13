# Design doc: data-agent

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 4 · Service: agent (persona data), job đồng bộ Gold
Liên quan: [PRD lát 4](../product/prd/slice-4.md), [agent-v2](agent-v2.md), [ops-console](ops-console.md), [PRFAQ_ops](../product/PRFAQ_ops.md), [THREAT_MODEL_agent](../security/THREAT_MODEL_agent.md) (A10), [DATA_PRIVACY](../security/DATA_PRIVACY.md), [PRODUCT_RESEARCH mục 8.3](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Ops và chủ dự án muốn hỏi số liệu bằng tiếng Việt ("doanh thu theo danh mục tuần trước"). Bài học Uber QueryGPT (PRODUCT_RESEARCH 8.3): chia theo **workspace** nghiệp vụ, agent chọn bảng và **người dùng xác nhận**, cắt cột thừa; đo bằng golden SQL, tỉ lệ chạy được và có dữ liệu; ảo giác bảng/cột chưa giải quyết.
Hiện trạng (đọc code):
- dbt chạy trên **Spark Thrift** (`profiles.yml`: `type: spark`, `auth: NONE`), catalog Iceberg **JDBC trên Postgres**, dữ liệu ở MinIO.
- Gold có star schema có mô tả (`_core__models.yml`): `dim_product`, `dim_brand`, `dim_seller`, `dim_category`, `dim_customer`, `dim_date`, `fact_review`, `fact_product_snapshot_daily`, `gold_rfm_segments`, `gold_brand_health_daily`…
- `dim_customer` hiện chứa `customer_name` lấy từ review Tiki (tên thật). Với nguồn dữ liệu mới (ADR-0012) các model Gold sẽ dựng lại từ Amazon/REES46, `dim_customer` chỉ còn ID giả; vẫn giữ quy tắc "không chép cột PII" làm hàng rào.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** ≥ 80% đúng trên bộ ~50 câu hỏi (EVAL_PLAN); không thể ghi/xóa dữ liệu; không lộ PII; hiển thị SQL để kiểm.
- **Không phải:** truy vấn dữ liệu nghiệp vụ trực tiếp (DB của service); dashboard tự sinh.

## 3. Sản phẩm (lớp 1)
Trong ops-console: ô hỏi → agent đề xuất **workspace + bảng** (người dùng xác nhận/sửa) → SQL hiển thị → kết quả bảng + biểu đồ đơn giản + một câu diễn giải. Nút "SQL sai" để gán nhãn.

## 4. Kỹ thuật (lớp 2)
### 4.1 Truy vấn ở đâu
| Phương án | Đánh giá |
|---|---|
| Spark Thrift hiện có | `auth: NONE`, không có vai trò chỉ đọc → **không ép được chỉ đọc**; khởi động chậm |
| DuckDB đọc Iceberg | Phần mở rộng Iceberg của DuckDB gắn được REST catalog (S3, S3 Tables, GCS) ([DuckDB](https://duckdb.org/docs/current/core_extensions/iceberg/catalogs) 📘) hoặc đọc thẳng metadata của từng bảng không qua catalog, chỉ đọc ([DuckDB overview](https://duckdb.org/docs/current/core_extensions/iceberg/overview) 📘); **catalog JDBC hiện tại không được hỗ trợ**; repo ghi phần mở rộng còn thử nghiệm |
| **Bản sao Gold sang Postgres** | Gold nhỏ (catalog vài nghìn sản phẩm, dữ liệu tổng hợp) → job sau dbt chép sang `gold_mirror_db`; user Postgres **chỉ đọc**, `statement_timeout`, giới hạn dòng |
**Chọn bản sao Postgres** cho lát 4: kiểm soát quyền chắc chắn bằng cơ chế của DB, đúng A10. Xem lại DuckDB nếu sau này chuyển Iceberg sang REST catalog.

### 4.2 Bản sao Gold
- Job Airflow `gold_mirror` chạy sau dbt: đọc bảng Gold qua Spark, ghi Postgres (thay thế nguyên bảng trong transaction).
- **Không chép cột PII:** bỏ `customer_name`; sửa luôn `dim_customer` ở dbt (bỏ cột, khóa chỉ là ID băm) theo DATA_PRIVACY.
- Chỉ chép bảng có trong danh sách cho phép `configs/data_agent/workspaces.yaml`.

### 4.3 Workspace
`workspaces.yaml`: mỗi workspace (ví dụ `sales`, `catalog`, `reviews`, `experiments`) gồm danh sách bảng, mô tả bảng/cột lấy từ `_core__models.yml`, 5–10 cặp câu hỏi–SQL mẫu, chỉ dẫn nghiệp vụ ("doanh thu = GMV đơn CONFIRMED, trừ hủy").

### 4.4 Luồng agent (persona data, khung agent-v2)
1. **Chọn workspace** (LLM phân loại hẹp — QueryGPT thấy LLM làm phân loại hẹp tốt).
2. **Đề xuất bảng** → `data-tables` part trong stream, người dùng xác nhận (giống thẻ duyệt, không tốn tiền).
3. **Cắt cột**: chỉ đưa mô tả các cột liên quan vào prompt.
4. **Sinh SQL** → kiểm bằng parser (`sqlglot`): chỉ một câu `SELECT`/`WITH`, chỉ bảng trong workspace, thêm `LIMIT 1000` nếu thiếu.
5. Chạy với user chỉ đọc, timeout 10 s → trả bảng + biểu đồ + diễn giải. Lỗi SQL → cho model sửa 1 lần.

## 5. ML/AI (lớp 3)
- Bộ đánh giá: 50 câu hỏi kinh doanh tiếng Việt + SQL chuẩn do chủ dự án viết; đo **kết quả trùng** (so tập dòng sau chuẩn hóa), đúng workspace, đúng bảng, chạy được, có dòng (theo các chỉ số QueryGPT).
- Hai chế độ đo: đầu-cuối và cấp sẵn đúng bảng (đo riêng khâu sinh SQL).
- Câu bị bấm "SQL sai" → bổ sung vào bộ đánh giá.

## 6. Vận hành (lớp 4)
- Metric: tỉ lệ SQL bị parser từ chối, timeout, chi phí/câu hỏi (virtual key `data-agent`).
- Bản sao lỗi → agent báo "dữ liệu có thể cũ, cập nhật lần cuối lúc…".

## 7. Bảo mật và quyền riêng tư
- A10: quyền chỉ đọc ở **DB**, không dựa vào prompt; parser là lớp thứ hai.
- Không có PII trong bản sao; chỉ vai trò `ops`/`admin` dùng được.
- Spark Thrift `auth: NONE` và mật khẩu catalog mặc định `password` trong compose → chỉ mạng nội bộ, không expose (compose-and-gateway); ghi vào nợ kỹ thuật.

## 8. Phương án đã cân nhắc
- Cho agent chạy SQL trên Spark Thrift kèm lọc câu lệnh bằng regex: loại — không có lớp quyền thật.
- Semantic layer (metric định nghĩa sẵn) thay text-to-SQL: an toàn hơn nhưng kém linh hoạt; có thể kết hợp sau qua "chỉ dẫn nghiệp vụ" trong workspace.

## 9. Câu hỏi mở
- Có chuyển Iceberg sang REST catalog (để DuckDB/Trino đọc được) không? Ngoài phạm vi lát 4.

## 10. Nguồn
[DuckDB — Iceberg catalogs](https://duckdb.org/docs/current/core_extensions/iceberg/catalogs) 📘 · [DuckDB — Iceberg overview](https://duckdb.org/docs/current/core_extensions/iceberg/overview) 📘 · [duckdb-iceberg (GitHub)](https://github.com/duckdb/duckdb-iceberg) 📙 · [PRODUCT_RESEARCH mục 8.3](../../PRODUCT_RESEARCH.md) (Uber QueryGPT) · Code: `dbt_project/.dbt/profiles.yml`, `_core__models.yml`, `docker-compose.infra.yml`.
