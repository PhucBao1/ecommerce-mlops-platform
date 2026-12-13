# Design doc: catalog-enrichment

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 3 · Service: enrichment
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [catalog](catalog.md) mục 4.1 (`product_attributes.source/confidence`), [seller-center](seller-center.md), [search](search.md), [llm-gateway](llm-gateway.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục 4](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Catalog lấy từ Amazon Reviews 2023 (ADR-0012): nhiều sản phẩm đã có `details` (thuộc tính dạng khóa–giá trị) nhưng khóa không chuẩn ("Item Weight"/"Weight"), thiếu không đều giữa các sản phẩm, và **bằng tiếng Anh** trong khi storefront tiếng Việt. Thuộc tính bẩn làm hỏng bộ lọc search, đặc trưng xếp hạng và lựa chọn của agent. Cách ngành làm (PRODUCT_RESEARCH mục 4): Walmart dùng một LLM **trích xuất** và một LLM khác **kiểm tra chất lượng**, chỉ đưa thẳng vào catalog thuộc tính vượt ngưỡng chính xác; Shopify chỉ điền giá trị khi có bằng chứng cho đúng biến thể đó, embedding để thu hẹp ứng viên còn LLM quyết định.
Phạm vi lát 3: chuẩn hóa khóa/giá trị `details` theo taxonomy, trích thuộc tính còn thiếu từ tiêu đề + gạch đầu dòng tính năng, đưa ra bản tiếng Việt; gợi ý cho sản phẩm người bán tạo mới; **không** gom sản phẩm trùng (để sau).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** precision ≥ 90% trên thuộc tính được tự động ghi; phần còn lại vào hàng chờ người bán duyệt; chi phí trong ngân sách key `enrichment-jobs`.
- **Không phải:** fine-tune/chưng cất model ở lát 3 (khi có đủ nhãn mới làm); thuộc tính từ ảnh.

## 3. Sản phẩm (lớp 1)
- Người bán tạo sản phẩm → thấy gợi ý thuộc tính có nhãn "đề xuất bởi AI", độ tin cậy, nút chấp nhận/sửa.
- Trang "Chất lượng listing": thiếu thuộc tính nào, mô tả quá ngắn.
- Metric: độ đầy đủ thuộc tính (catalog mục 3), tỉ lệ đề xuất được chấp nhận không sửa, tỉ lệ search không có kết quả khi lọc theo thuộc tính.

## 4. Kỹ thuật (lớp 2)
### 4.1 Taxonomy
`configs/taxonomy/<category>.yaml`: danh sách thuộc tính, kiểu (`enum|number+unit|text|bool`), giá trị cho phép, bắt buộc hay không. Bắt đầu với 4 nhánh có nhiều sản phẩm trong tập con: Điện thoại, Tai nghe, Phụ kiện sạc (Cell_Phones_and_Accessories, Electronics) và Thiết bị nhà bếp (Home_and_Kitchen). Khóa thuộc tính chuẩn có cả tên tiếng Việt và ánh xạ từ các khóa `details` tiếng Anh thường gặp.

### 4.2 Pipeline (batch, và theo event khi người bán tạo/sửa)
1. **Luật trước:** ánh xạ khóa `details` đồng nghĩa ("Item Weight"/"Weight", "Battery Capacity"/"Battery") sang khóa chuẩn bằng từ điển, chuẩn hóa đơn vị → phần lớn thuộc tính lấy được không cần LLM.
2. **Trích xuất (LLM, alias `chat-default`):** cho thuộc tính còn thiếu sau bước 1 — đầu vào tiêu đề + gạch đầu dòng tính năng (tiếng Anh gốc), đầu ra JSON theo **schema sinh từ taxonomy** (enum giá trị cho phép); mỗi giá trị kèm `evidence` (đoạn văn bản gốc). Không có bằng chứng → `null`.
3. **Kiểm tra (LLM thứ hai, alias `judge`):** xem từng giá trị + bằng chứng, trả `accept|reject|unsure`.
4. **Ghi:** `accept` và thuộc tính đó có precision trên bộ kiểm thử ≥ ngưỡng → ghi `product_attributes(source=enrichment, confidence)`; còn lại → `enrichment_suggestions` chờ người bán.
5. Phát `catalog.product.upserted.v1` khi thuộc tính thay đổi → search reindex.

### 4.3 Dữ liệu (`enrichment_db`)
`enrichment_jobs(id, scope, status, cost_usd, started_at)`, `enrichment_suggestions(product_id, key, value, evidence, extractor_verdict, checker_verdict, status{pending|accepted|edited|rejected}, decided_by)`.

### 4.4 API
`GET /v1/products/{id}/suggestions`, `POST /v1/suggestions/{id}:accept|:reject` (người bán), `POST /v1/jobs` (ops/admin). Tool agent seller: `listing_quality`, `suggest_attributes`.

## 5. ML/AI (lớp 3)
- **Bộ kiểm thử tự động (mới nhờ dữ liệu Amazon):** với sản phẩm có `details` đầy đủ, **giấu `details`** rồi trích từ tiêu đề + tính năng, so với `details` gốc → đo precision/recall theo từng thuộc tính trên hàng nghìn sản phẩm mà không cần gán nhãn tay.
- **Bộ kiểm thử tay:** 300 sản phẩm cho phần đầu ra tiếng Việt (giá trị enum đã dịch, đơn vị), tách khỏi ví dụ trong prompt.
- Ngưỡng tự động ghi đặt theo thuộc tính (thuộc tính nào chưa đạt 90% thì luôn qua người bán).
- Theo dõi tỉ lệ người bán sửa đề xuất như nhãn mới → dùng cho vòng cải thiện; chưng cất sang model nhỏ khi có ≥ vài nghìn nhãn (*để sau*).
- So model API vs local trên cùng bộ kiểm thử tiếng Việt trước khi chuyển (COST mục 4).

## 6. Vận hành (lớp 4)
- Chạy batch theo lô 50 sản phẩm, dừng khi gần hết ngân sách key (gateway trả 422).
- Metric: chi phí/1.000 sản phẩm, tỉ lệ `null`, tỉ lệ checker từ chối.

## 7. Bảo mật và quyền riêng tư
- Mô tả sản phẩm có thể chứa chỉ thị prompt injection → đầu ra bị ép theo schema enum, không có tool, không có hành động ghi ngoài bảng đề xuất.
- Không gửi dữ liệu người dùng; chỉ dữ liệu sản phẩm.

## 8. Phương án đã cân nhắc
- Một LLM vừa trích xuất vừa tự đánh giá: loại — mất lớp kiểm độc lập (cách Walmart tách writer/editor).
- Chỉ luật: không xử lý được mô tả tự do.

## 9. Câu hỏi mở
- Có dùng taxonomy mã nguồn mở của Shopify làm khung rồi Việt hóa không? *Chưa research cấu trúc cụ thể.*

## 10. Nguồn
[PRODUCT_RESEARCH mục 4](../../PRODUCT_RESEARCH.md) (Walmart, Shopify — đã đọc ở đợt research) · [data-foundation](data-foundation.md) (trường `details` của Amazon Reviews 2023).
