# Design doc: catalog-enrichment

Trạng thái: Implemented · Ngày: 25/12/2026 · Lát cắt: 3 · Service: enrichment
Liên quan: [PRD lát 3](../product/prd/slice-3.md), [catalog](catalog.md) mục 4.1 (`product_attributes.source/confidence`), [seller-center](seller-center.md), [search](search.md), [llm-gateway](llm-gateway.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục 4](../../PRODUCT_RESEARCH.md)

## 1. Bối cảnh và phạm vi
Catalog lấy từ Amazon Reviews 2023 (ADR-0012): nhiều sản phẩm đã có `details` (thuộc tính dạng khóa–giá trị) nhưng khóa không chuẩn ("Item Weight"/"Weight"), thiếu không đều giữa các sản phẩm, và **bằng tiếng Anh** trong khi storefront tiếng Việt. Thuộc tính bẩn làm hỏng bộ lọc search, đặc trưng xếp hạng và lựa chọn của agent. Cách ngành làm (PRODUCT_RESEARCH mục 4): Walmart dùng một LLM **trích xuất** và một LLM khác **kiểm tra chất lượng**, chỉ đưa thẳng vào catalog thuộc tính vượt ngưỡng chính xác; Shopify chỉ điền giá trị khi có bằng chứng cho đúng biến thể đó, embedding để thu hẹp ứng viên còn LLM quyết định.
Phạm vi lát 3: nhận ra khóa `details` đồng nghĩa theo taxonomy, trích thuộc tính còn thiếu từ tiêu đề, gạch đầu dòng và mô tả, hiển thị bằng tiếng Việt; gợi ý cho sản phẩm người bán tạo mới; **không** gom sản phẩm trùng (để sau).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** precision ≥ 90% trên thuộc tính được tự động ghi; phần còn lại vào hàng chờ người bán duyệt; chi phí trong ngân sách key `enrichment-jobs`.
- **Không phải:** fine-tune/chưng cất model ở lát 3 (khi có đủ nhãn mới làm); thuộc tính từ ảnh.

## 3. Sản phẩm (lớp 1)
- Người bán tạo sản phẩm → thấy gợi ý thuộc tính có nhãn "đề xuất bởi AI", độ tin cậy, nút dùng, sửa, bỏ qua. Giá trị được dùng đi vào form, người bán lưu như sửa tay.
- Gợi ý hiện ngay trên trang sửa sản phẩm, giao diện hỏi lại mỗi 2 giây tới khi gợi ý theo kịp bản vừa lưu; đo trên máy dev hai lần: 4,9 và 6,3 giây từ lúc lưu (`make e2e-llm`).
- Trang "Chất lượng tin đăng": thiếu thuộc tính nào, mô tả quá ngắn.
- Metric: độ đầy đủ thuộc tính (catalog mục 3), tỉ lệ đề xuất được chấp nhận không sửa, tỉ lệ search không có kết quả khi lọc theo thuộc tính.

## 4. Kỹ thuật (lớp 2)
### 4.1 Taxonomy
`configs/taxonomy/<nhánh>.yaml` cho 4 nhánh: `phone`, `headphone`, `charging`, `kitchen` (khoảng 1.420 sản phẩm trên storefront). Khung mượn cách tổ chức của taxonomy mã nguồn mở Shopify: danh mục → thuộc tính → **tập giá trị đóng**; giá trị chọn theo dữ liệu Amazon đang có.
- Kiểu chỉ có `enum` và `number` kèm đơn vị. Không có chữ tự do, nên nội dung mô tả không đi thẳng vào catalog được.
- `key` là khóa ghi vào catalog, trùng khóa `details` hay gặp nhất; `aliases` là các khóa đồng nghĩa. Có dưới bất kỳ tên nào thì không tính là thiếu.
- Giá trị lưu tiếng Anh (ADR-0015); `vi` chỉ để hiển thị.

### 4.2 Pipeline
1. **Bản chụp:** consumer `catalog.product.upserted.v1` lưu nội dung, thuộc tính đã có và thuộc tính còn thiếu. Dựng lần đầu bằng `python -m catalog.republish`.
2. **Hàng đợi:** sản phẩm do người bán hoặc trợ lý tạo/sửa, nội dung đã đổi và còn thiếu thuộc tính thì được trích ngay. Hàng còn lại chờ job của ops. LLM không gọi trong consumer, nên LLM hỏng không đẩy event vào DLQ; lỗi thì thử lại 5 lần, giãn dần.
3. **Trích (alias `chat-default`):** JSON theo schema sinh từ taxonomy, mỗi giá trị kèm đoạn nguyên văn.
4. **Server kiểm bằng chứng:** đoạn trích phải có thật trong nội dung; từ của giá trị phải nằm trong đoạn; số phải đi kèm đúng đơn vị. Không đạt thì bỏ giá trị.
5. **Ghi hoặc gợi ý:** chỉ job chạy lô được ghi thẳng, và chỉ thuộc tính đạt ngưỡng ở mục 5. Còn lại thành gợi ý.

Không có LLM thứ hai để kiểm tra. Đã thử trên 600 sản phẩm: precision đổi không quá 0,03 ở mọi thuộc tính trừ một thuộc tính chỉ có 10 mẫu, mà tốn thêm một lời gọi. Hai alias cũng cùng là một model nên không độc lập.

**Ghi vào catalog:** `POST /v1/internal/products/{id}/attributes`, chỉ nhận token `svc-enrichment`. Chỉ thêm khóa chưa có, bỏ qua sản phẩm người bán đã sửa, có trong lịch sử thay đổi để người bán hoàn tác.

**Kết quả của gợi ý** đọc từ event khi người bán lưu: giữ nguyên chữ thì `accepted`, khác thì `edited` kèm giá trị cuối (US-3.1 AC3). Giá trị đã bỏ qua không gợi ý lại.

### 4.3 Dữ liệu (`enrichment_db`)
| Bảng | Nội dung |
|---|---|
| `products` | Bản chụp, `missing`, `missing_required`, `input_hash`/`extracted_hash` (đã trích nội dung này chưa), `queued_at` |
| `suggestions` | `attribute`, `value`, `evidence`, `confidence`, `status{pending,accepted,edited,rejected,written,superseded}`, `final_value`, `decided_by`; mỗi thuộc tính của một sản phẩm có tối đa một gợi ý `pending` |
| `enrichment_jobs` | `status{QUEUED,RUNNING,DONE,STOPPED_BUDGET,FAILED}`, số sản phẩm xong/hỏng, số gợi ý, số đã ghi, `cost_usd` |

### 4.4 API
| Endpoint | Ai gọi |
|---|---|
| `GET /v1/seller/products/{id}/suggestions` | người bán; trợ lý có `catalog:read` |
| `POST /v1/seller/suggestions/{id}:reject` | người bán; trợ lý có `seller:catalog:write` |
| `GET /v1/seller/listing-quality` | người bán; trợ lý có `catalog:read` |
| `POST /v1/jobs`, `GET /v1/jobs/{id}` | `ops`, `admin` |

Không có `:accept`: nhận gợi ý là lưu sản phẩm qua catalog, để chỉ có một đường ghi. Tool agent seller `listing_quality`, `suggest_attributes` (chặng 7) đọc hai API trên.

## 5. ML/AI (lớp 3)
**Bộ chấm** (`make enrichment-eval`): lấy sản phẩm **ngoài** storefront có từ 3 thuộc tính chuẩn hóa được, giấu `details`, trích lại rồi so. Chia theo mã băm: 30% để chỉnh prompt và khung, 70% giữ riêng, chạy khi đã chốt.

**Luật tự ghi**, đặt trước khi xem kết quả tập giữ riêng: precision ≥ 0,90 và ít nhất 100 giá trị đã chấm. Số đo nằm ở `configs/taxonomy/precision.json` cùng dấu vân tay của prompt, khung và alias; lệch dấu vân tay thì không ghi gì và CI báo lỗi. Độ tin cậy hiển thị cho người bán cũng là số này, không phải lời LLM tự chấm.

**Kết quả tập giữ riêng** (2.400 sản phẩm, `gpt-6-luna`, 0,18 USD/1.000 sản phẩm):
| Nhánh | Được tự ghi (precision) | Luôn qua người bán (precision) |
|---|---|---|
| phone | os 0,997 · color 0,984 · battery 0,974 · screen 0,971 · network 0,909 | ram 0,887 · storage 0,879 · carrier 0,808 |
| headphone | color 0,965 · connection 0,929 | form 0,866 · charging_time 0,885; jack, noise_control chưa đủ mẫu |
| charging | mounting 0,977 · color 0,969 | ports 0,891 · wattage 0,742 · connector 0,358; battery chưa đủ mẫu |
| kitchen | color 0,912 · capacity 0,908 | dishwasher_safe 0,888 · pieces 0,816 · material 0,793; nonstick, shape, wattage chưa đủ mẫu |

Cận dưới khoảng tin cậy 95% của ba thuộc tính được tự ghi thấp hơn 0,90: capacity 0,84, color (kitchen) 0,87, network 0,88. `details` cũng không phải nhãn hoàn hảo: nhiều ca lệch ở tập chỉnh là do `details` ghi sai.

**Kiểm trên storefront:** job đầu tiên ghi 149 giá trị; đọc tay cả 149 thì 7 cái sai (đúng 95,3%). Bốn cái do lệch đơn vị ("5kg" thành 5 lít), nên thêm luật số phải đi kèm đơn vị rồi chấm lại từ kết quả đã lưu. Ba cái sai ý nghĩa: tải trọng cân thành dung tích, màu của túi tặng kèm, sạc dự phòng có phích cắm thành "Wall Mount". Đã gỡ cả 7, cùng 1 giá trị đúng nhưng đoạn trích ("3C") không ghi đơn vị; còn 141.

**Giới hạn:** tập giữ riêng không lộ lỗi này, vì cân và đèn khò không khai "Capacity" nên không được chấm. Precision đo trên hàng **có** thuộc tính, còn job ghi vào hàng **thiếu** thuộc tính. Sau mỗi lần chạy lô lớn phải đọc tay một mẫu.

**Bộ 300 sản phẩm trên storefront** (US-3.3 AC3, `configs/eval/enrichment_labels.csv`, mỗi sản phẩm một giá trị lấy ngẫu nhiên trong gợi ý và giá trị đã ghi). Đây là **nhãn máy**, chờ chủ dự án duyệt.
- Hiển thị tiếng Việt: lần đầu 11/300 sai vì nhãn "Jack 3,5 mm" bị YAML cắt ở dấu phẩy; đã sửa, còn 0.
- Giá trị đúng với sản phẩm: 287/300 (95,7%). Ca sai hay gặp: số món của một phần trong bộ, vật liệu hoặc hình dạng của chi tiết phụ, cổng sạc bị coi là giắc âm thanh.

- Tỉ lệ người bán sửa gợi ý (`edited`) dùng làm nhãn mới; chưng cất sang model nhỏ khi có vài nghìn nhãn (*để sau*).

## 6. Vận hành (lớp 4)
- Lô 50 sản phẩm. Tiến độ nằm ở từng sản phẩm, nên job dừng ở đâu cũng chạy tiếp được mà không trích lại.
- Job dừng (`STOPPED_BUDGET`) khi khóa `enrichment-jobs` còn dưới 10% ngân sách, để phần đó cho gợi ý của người bán. Gateway cập nhật chi tiêu trễ khoảng một phút; vượt hẳn thì gateway từ chối và job cũng dừng sạch.
- Chạy hết 4 nhánh: 1.385 sản phẩm trong khoảng 6,5 phút, 0,22 USD.
- Metric: `enrichment_llm_cost_usd_total`, `enrichment_values_total{result}`, `enrichment_suggestions_total{status}`, `enrichment_queue_oldest_seconds`, `enrichment_extract_seconds`. Xử lý sự cố: RB-13.

## 7. Bảo mật và quyền riêng tư
- Mô tả sản phẩm có thể chứa prompt injection → đầu ra ép theo giá trị đóng, server kiểm bằng chứng, không có tool; đường ghi vào catalog chỉ thêm khóa còn thiếu.
- Không gửi dữ liệu người dùng; chỉ dữ liệu sản phẩm. `seller_id` lấy từ token.

## 8. Phương án đã cân nhắc
- LLM thứ hai kiểm tra: đã thử, bỏ (mục 4.2).
- Dùng độ tin cậy LLM tự khai: loại — không hiệu chuẩn, trong khi đã có precision đo được.
- Dùng nguyên taxonomy Shopify: loại — quá rộng so với dữ liệu, phải ánh xạ lại khóa Amazon; chỉ mượn cấu trúc.
- Chỉ luật: không xử lý được mô tả tự do.

## 9. Câu hỏi mở
- Chấm thế nào cho hàng không khai thuộc tính trong `details` (mục 5, giới hạn)? Hiện dựa vào đọc tay.

## 10. Nguồn
[PRODUCT_RESEARCH mục 4](../../PRODUCT_RESEARCH.md) (Walmart, Shopify) · [Shopify/product-taxonomy](https://github.com/Shopify/product-taxonomy) (giấy phép MIT, xem cấu trúc 25/12/2026) · [data-foundation](data-foundation.md) (trường `details` của Amazon Reviews 2023).
