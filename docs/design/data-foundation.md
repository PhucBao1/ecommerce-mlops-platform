# Design doc: data-foundation

Trạng thái: Draft · Ngày: 13/12/2026 · Lát cắt: 1 · Service: pipeline dữ liệu, job dịch, simulator
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [ADR-0012](../architecture/adr/0012-data-sources-amazon-rees46-vispam.md), [ADR-0013](../architecture/adr/0013-money-in-usd.md), [ADR-0014](../architecture/adr/0014-data-platform-on-aws.md), [ARCHITECTURE_V2 mục 13](../architecture/ARCHITECTURE_V2.md), [catalog](catalog.md), [recsys-v2](recsys-v2.md), [review](review.md), [fraud-detection](fraud-detection.md), [tracking-and-experiment](tracking-and-experiment.md), [DATA_PRIVACY](../security/DATA_PRIVACY.md)

> Thay cho bản cũ `data-foundation` (Tiki + REES46). Lý do đổi: ADR-0012.

## 1. Bối cảnh và phạm vi
| Nguồn | Có gì | Vai trò |
|---|---|---|
| **Amazon Reviews 2023** (McAuley Lab) | Toàn bộ: 571,54 triệu review, 54,51 triệu user, 48,19 triệu sản phẩm, 750 GB ([Hugging Face](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023) 📗). Metadata: tiêu đề, gạch đầu dòng tính năng, mô tả, giá (USD lúc thu thập), ảnh, `store`, danh mục phân cấp, `details` (thuộc tính), `parent_asin`, `bought_together`. Review: rating, tiêu đề, nội dung, `asin`, `parent_asin`, `user_id`, thời gian, `verified_purchase`, `helpful_vote` ([trang dataset](https://amazon-reviews-2023.github.io/) 📗) | Catalog, review, tương tác cho ML |
| **REES46** | Event `view`/`cart`/`remove_from_cart`/`purchase` theo `user_session`, kèm `product_id`, `category_code`, brand, giá; tháng 11/2019 khoảng 9 GB, có dòng trùng ([YDB](https://ydb-platform--ydb.viewer.diplodoc.com/en/analyst/datasets/ecommerce) 📘) | Hành vi theo phiên: funnel, simulator, mô hình phiên |
| **ViSpamReviews** | Review tiếng Việt từ sàn TMĐT VN, gán nhãn spam nhị phân và đa lớp; PhoBERT đạt macro-F1 86,89% (nhị phân), 72,17% (đa lớp) ([arXiv 2207.14636](https://arxiv.org/abs/2207.14636) 📘); dữ liệu ở GitHub `sonlam1102/vispamdetection` | NLP tiếng Việt gốc: fraud, đánh giá mô hình tiếng Việt |
| ~~Tiki crawl~~ | — | **Bỏ** (ADR-0012) |

Ba danh mục Amazon dùng: `Electronics` (1,6 triệu sản phẩm, 43,9 triệu rating), `Cell_Phones_and_Accessories` (1,3 triệu / 20,8 triệu), `Home_and_Kitchen` (3,7 triệu / 67,4 triệu) ([Hugging Face](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023) 📗).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** tầng dữ liệu đầy đủ 3 danh mục cho ML; catalog tiếng Việt 20.000 sản phẩm phục vụ storefront; hành vi phiên REES46 trên đúng các sản phẩm đó; dữ liệu NLP tiếng Việt có nhãn; mọi giới hạn được ghi rõ.
- **Không phải:** dịch toàn bộ 48 triệu sản phẩm (khoảng 30,78 tỷ token metadata — không khả thi về chi phí); dịch mô tả dài; biến dữ liệu thành "dữ liệu thị trường Việt Nam".

## 3. Sản phẩm (lớp 1)
Không có tính năng trực tiếp. Hệ quả người dùng thấy: catalog lớn, có cây danh mục và thuộc tính; văn bản sản phẩm có nhãn **"Bản dịch máy"** và nút xem bản gốc tiếng Anh (storefront-ui). Metric dữ liệu: độ phủ dịch, điểm chất lượng dịch, tỉ lệ event REES46 ánh xạ được.

## 4. Kỹ thuật (lớp 2)

### 4.1 Tầng 1 — dữ liệu đầy đủ (tiếng Anh)
- Tải file `.jsonl.gz` review + meta của 3 danh mục → `bronze.amazon_reviews`, `bronze.amazon_meta` (phân vùng theo danh mục; review theo năm).
- Silver: chuẩn hóa kiểu, khử trùng review, `user_id` → `usr_az_<sha256(salt+id)[:12]>`, `parent_asin` là khóa sản phẩm.
- **`parent_asin` là sản phẩm, `asin` là biến thể:** tác giả bộ dữ liệu khuyên dùng `parent_asin` để nối metadata, còn `asin` thường phân biệt cỡ/màu ([thảo luận dataset](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/discussions/2) 📘). Metadata chỉ có ở mức `parent_asin` → biến thể chỉ biết qua review, không có giá/thuộc tính riêng.

### 4.2 Tầng 2 — catalog tiếng Việt (20.000 sản phẩm)
**Chọn sản phẩm** (job `catalog_subset`):
1. Lọc: có tiêu đề, có giá, có ≥ 1 ảnh, có ≥ 3 gạch đầu dòng tính năng, `rating_number` ≥ 20.
2. Phân tầng theo danh mục cấp 2–3 (để mọi nhánh đều có sản phẩm), trong mỗi nhánh lấy theo `rating_number` giảm dần, tổng 20.000.
3. Ghi `silver.catalog_subset(parent_asin, category_path, selected_rank)`; tăng kích thước sau chỉ cần đổi tham số.

**Giá:** giữ nguyên giá USD lúc thu thập, lưu thành số nguyên cent ([ADR-0013](../architecture/adr/0013-money-in-usd.md)). Đây là giá chụp tại một thời điểm, không có lịch sử giá. Chỉ cổng VNPay quy đổi sang VND lúc thanh toán (payment-sandbox).

**Dịch** (job `catalog_translate`, chạy theo lô):
- Phạm vi: tiêu đề, gạch đầu dòng tính năng, tên danh mục, khóa thuộc tính trong `details` (qua bảng từ điển cố định). **Không** dịch mô tả dài ở lát 1.
- Model chính: **VinAI Translate en2vi** chạy local. VinAI công bố họ model này là model dịch Việt–Anh; bản en2vi có 448M tham số và giấy phép **GNU AGPL-3.0** ([GitHub VinAI_Translate](https://github.com/VinAIResearch/VinAI_Translate) 📗). Chạy batch trên EC2 GPU spot cùng region với bucket (ADR-0014), hoặc CPU cho lô nhỏ.
- **Bảo vệ token không được dịch:** brand, mã model, đơn vị, số ("Galaxy S23 Ultra 256GB", "USB-C 65W") thay bằng placeholder trước khi dịch rồi trả lại sau.
- So sánh với LLM (alias `chat-default`) trên 200 sản phẩm để chọn: chấm tay (đúng nghĩa, tự nhiên, giữ thông số) + kiểm tự động (số và mã model giữ nguyên, tỉ lệ độ dài hợp lý). Chọn phương án tốt hơn trong ngân sách.
- Lưu cả hai: `title_en`, `title_vi`, `features_en[]`, `features_vi[]`, `translation_model`, `translation_qc_score`.

**Ước lượng khối lượng:** metadata trung bình ~1.000 token/sản phẩm (1,7 tỷ token / 1,6 triệu sản phẩm ở Electronics); chỉ dịch tiêu đề + tính năng → ước tính 20–40 triệu token cho 20.000 sản phẩm (*ước tính của tôi, đo lại trên mẫu*).

### 4.3 Hành vi theo phiên (REES46 → tập con)
Giữ phương pháp của bản cũ, đổi đích:
1. Bảng tay `configs/data/rees46_amazon_category_map.csv`: `category_code` REES46 → nhánh danh mục Amazon trong tập con (`electronics.smartphone` → Cell Phones/…/Smartphones, `appliances.kitchen.*` → Home_and_Kitchen/…).
2. Trong mỗi cặp danh mục: ánh xạ theo **phân vị giá**, ưu tiên cùng brand. Cho phép nhiều-một.
3. Bảng `silver.rees46_product_map(rees46_product_id, parent_asin, method, price_pct_gap)`.
- REES46 dùng cho **funnel, simulator, mô hình phiên**; **không** dùng làm nguồn chính cho gợi ý cá nhân hóa (đã có tương tác Amazon thật) → giảm ảnh hưởng của ánh xạ nhiều-một.

### 4.4 ViSpamReviews
Tải từ GitHub của tác giả → `bronze.vispam_reviews` → Silver (che SĐT/email/link). Dùng cho: huấn luyện/đánh giá phân loại spam tiếng Việt (fraud-detection), tập đánh giá PhoBERT.

### 4.5 Bảng dữ liệu (Iceberg)
| Tầng | Bảng |
|---|---|
| Bronze | `amazon_reviews`, `amazon_meta`, `rees46_raw`, `vispam_reviews` |
| Silver | `products` (3 danh mục), `reviews`, `catalog_subset`, `catalog_vi` (bản dịch), `rees46_product_map`, `behavior_events` (`source{amazon_review|rees46_backfill|live}`), `vispam_clean` |
| Gold | `dim_product`, `dim_category`, `dim_store`, `dim_date`, `dim_customer` (chỉ ID giả), `fct_reviews`, `fct_user_item_interactions`, `fct_daily_product_demand`, `fct_sessions`, `fct_funnel_daily` |

### 4.6 Đưa hành vi vào hệ thống (giữ từ bản cũ)
1. **Backfill lịch sử** (Spark batch) vào Iceberg, **không** qua Kafka.
2. **Simulator sống** (`tools/simulator/`): phát lại phiên REES46 đã ánh xạ bằng cách **gọi API thật** (search, xem, thêm giỏ, checkout) với tốc độ cấu hình được; event có `simulated=true`.

### 4.7 Kiểm tra (Great Expectations + báo cáo)
| Kiểm tra | Ngưỡng |
|---|---|
| Tập con: mọi sản phẩm có `title_vi`, ≥ 3 `features_vi`, `price_cents` > 0 | 100% |
| Dịch: mã model/số trong bản gốc còn nguyên trong bản dịch | ≥ 99% |
| Dịch: điểm chấm tay trên mẫu 200 | Báo cáo; dưới mức chấp nhận thì đổi model |
| REES46: tỉ lệ event giữ lại sau ánh xạ danh mục | Báo cáo |
| REES46: phễu view → cart → purchase trước/sau | Không đổi |
| Review: khử trùng, `parent_asin` tồn tại trong meta | 100% |

## 5. ML/AI (lớp 3)
- Recsys, forecast, fraud, uplift dùng tầng 1/Gold; phục vụ trên tầng 2 (cùng `parent_asin`).
- **Giới hạn phải ghi trong báo cáo:** văn bản tiếng Việt là dịch máy; review là của người mua Amazon (không phải Việt Nam); giá là giá USD chụp một thời điểm; hành vi phiên REES46 vẫn ánh xạ nhiều-một; review là **tín hiệu thay** cho mua hàng (không phải mọi người mua đều review).

## 6. Vận hành (lớp 4)
- DAG Airflow: `amazon_ingest` (chạy tay theo danh mục), `catalog_subset`, `catalog_translate`, `rees46_backfill`, `vispam_ingest`. Gỡ DAG `tiki_crawl`.
- **Nơi lưu và chạy ([ADR-0014](../architecture/adr/0014-data-platform-on-aws.md)):** Bronze/Silver/Gold đầy đủ ở `s3://${project_name}-lakehouse/` (region `ap-southeast-1`), Iceberg giữ JDBC catalog trên RDS. Job nặng chạy trong container trên EC2 spot cùng region; tải từ S3 xuống EC2 cùng region không mất phí truyền dữ liệu.
- **Hai môi trường, một code:** `DATA_ENV=aws` dùng dữ liệu đầy đủ; `DATA_ENV=dev` dùng mẫu trên MinIO ở máy dev (tập con 20.000 sản phẩm cùng review của chúng, cộng 1% user chọn theo băm `user_id`). Job mẫu `make_dev_sample` chạy trên AWS rồi tải mẫu về một lần.
- **Chịu được spot bị thu hồi:** ghi theo phân vùng (danh mục, năm) hoặc theo lô; mỗi phân vùng là một commit Iceberg; chạy lại thì bỏ qua phần đã xong.
- **Sau này chuyển sang EMR Serverless** (ADR-0014 bước 2): mỗi job là script `spark-submit` độc lập, nhận đường dẫn/catalog qua tham số.
- Dung lượng: 3 danh mục chiếm một phần của 750 GB tổng — đo ở lần nạp đầu, ghi lại vào đây và COST.md.
- Dịch: chạy trên GPU spot, lưu checkpoint theo lô để dừng/chạy lại không mất việc.

## 7. Bảo mật, quyền riêng tư, giấy phép
- `user_id` Amazon là định danh mờ → băm lại với salt; review có thể chứa thông tin cá nhân trong nội dung → bộ lọc che trước khi hiển thị.
- ViSpamReviews là review người thật trên sàn VN → che SĐT, email, link; chỉ dùng huấn luyện/đánh giá, không hiển thị trên storefront.
- **Giấy phép (kiểm trước khi demo công khai):**
  - Trang Amazon Reviews 2023 không ghi giấy phép, chỉ có thông báo bản quyền của McAuley Lab ([trang dataset](https://amazon-reviews-2023.github.io/) 📗).
  - Trang arXiv của ViSpamReviews ghi giấy phép CC BY-NC-SA 4.0 cho bài báo, không ghi giấy phép riêng cho dữ liệu ([arXiv](https://arxiv.org/abs/2207.14636) 📘).
  - VinAI Translate dùng AGPL-3.0: dùng nội bộ để dịch theo lô khác với cung cấp model như một dịch vụ mạng — *tôi không phải luật sư*, nếu public cần đọc kỹ điều khoản hoặc dùng LLM thay.
  - Ảnh sản phẩm là URL của Amazon → chỉ dùng demo cục bộ/riêng tư; demo công khai dùng ảnh placeholder.

## 8. Phương án đã cân nhắc
- Dịch toàn bộ hoặc dùng catalog tiếng Anh: xem ADR-0012.
- Dùng review Amazon dịch làm dữ liệu huấn luyện NLP tiếng Việt: loại — văn bản dịch máy không phản ánh cách người Việt viết; dùng ViSpamReviews.

## 9. Câu hỏi mở
- Kích thước mẫu dev (1% user) có đủ để chạy thử recsys trên máy dev không? Đo khi có mẫu.
- Có dịch mô tả dài cho 1.000 sản phẩm nổi bật nhất để trang sản phẩm đẹp hơn không?

## 10. Nguồn
[Amazon Reviews 2023 — Hugging Face](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023) 📗 · [Amazon Reviews 2023 — trang dataset](https://amazon-reviews-2023.github.io/) 📗 · [asin và parent_asin](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/discussions/2) 📘 · [ViSpamReviews (arXiv)](https://arxiv.org/abs/2207.14636) 📘 · [VinAI Translate](https://github.com/VinAIResearch/VinAI_Translate) 📗 · [YDB — REES46](https://ydb-platform--ydb.viewer.diplodoc.com/en/analyst/datasets/ecommerce) 📘 · [S3 — phí truyền dữ liệu](https://docs.aws.amazon.com/AmazonS3/latest/userguide/aws-billing-reports.html) 📗.
