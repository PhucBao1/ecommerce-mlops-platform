# Design doc: data-foundation

Trạng thái: Implemented trên máy dev (phần AWS chờ có tài khoản) · Ngày: 13/12/2026 · Lát cắt: 1 · Service: pipeline dữ liệu, simulator
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [ADR-0012](../architecture/adr/0012-data-sources-amazon-rees46-vispam.md), [ADR-0013](../architecture/adr/0013-money-in-usd.md), [ADR-0014](../architecture/adr/0014-data-platform-on-aws.md), [ADR-0015](../architecture/adr/0015-english-product-content.md), [ADR-0016](../architecture/adr/0016-dev-sample-built-locally.md), [ARCHITECTURE_V2 mục 13](../architecture/ARCHITECTURE_V2.md), [catalog](catalog.md), [recsys-v2](recsys-v2.md), [review](review.md), [fraud-detection](fraud-detection.md), [tracking-and-experiment](tracking-and-experiment.md), [DATA_PRIVACY](../security/DATA_PRIVACY.md)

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
- **Mục tiêu:** tầng dữ liệu đầy đủ 3 danh mục cho ML; catalog 20.000 sản phẩm (nội dung tiếng Anh gốc) phục vụ storefront; hành vi phiên REES46 trên đúng các sản phẩm đó; dữ liệu NLP tiếng Việt có nhãn; mọi giới hạn được ghi rõ.
- **Không phải:** dịch nội dung sản phẩm (ADR-0015); biến dữ liệu thành "dữ liệu thị trường Việt Nam".

## 3. Sản phẩm (lớp 1)
Không có tính năng trực tiếp. Hệ quả người dùng thấy: catalog lớn, có cây danh mục và thuộc tính; nội dung sản phẩm tiếng Anh trên giao diện tiếng Việt. Metric dữ liệu: độ đầy đủ trường, tỉ lệ event REES46 ánh xạ được.

## 4. Kỹ thuật (lớp 2)

### 4.1 Tầng 1 — dữ liệu đầy đủ (tiếng Anh)
- Tải file `.jsonl.gz` review + meta của 3 danh mục → `bronze.amazon_reviews`, `bronze.amazon_meta` (phân vùng theo danh mục; review theo năm).
- Silver: chuẩn hóa kiểu, khử trùng review, `user_id` → `usr_az_<sha256(salt+id)[:12]>`, `parent_asin` là khóa sản phẩm.
- **`parent_asin` là sản phẩm, `asin` là biến thể:** tác giả bộ dữ liệu khuyên dùng `parent_asin` để nối metadata, còn `asin` thường phân biệt cỡ/màu ([thảo luận dataset](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/discussions/2) 📘). Metadata chỉ có ở mức `parent_asin` → biến thể chỉ biết qua review, không có giá/thuộc tính riêng.

### 4.2 Tầng 2 — catalog storefront (tới 20.000 sản phẩm)
**Chọn sản phẩm** (job `catalog_subset`):
1. Lọc: có tiêu đề, có giá, có ≥ 1 ảnh, có ≥ 3 gạch đầu dòng tính năng, `rating_number` ≥ 20.
2. Phân tầng theo danh mục cấp 2–3 (để mọi nhánh đều có sản phẩm), trong mỗi nhánh lấy theo `rating_number` giảm dần, tổng 20.000.
3. Ghi `silver.catalog_subset(parent_asin, category_path, selected_rank)`; tăng kích thước sau chỉ cần đổi tham số. Phát triển với 2.000 sản phẩm đầu bảng (`selected_rank` ≤ 2000), cùng một lần lọc.

**Giá:** giữ nguyên giá USD lúc thu thập, lưu thành số nguyên cent ([ADR-0013](../architecture/adr/0013-money-in-usd.md)). Đây là giá chụp tại một thời điểm, không có lịch sử giá. Chỉ cổng VNPay quy đổi sang VND lúc thanh toán (payment-sandbox).

**Văn bản:** giữ nguyên tiếng Anh ([ADR-0015](../architecture/adr/0015-english-product-content.md)); chỉ bỏ thẻ HTML và khoảng trắng thừa. Nhãn tiếng Việt cho danh mục cấp cao viết tay trong `configs/data/category_labels_vi.yaml`.

**Tạo mẫu trên máy local** ([ADR-0016](../architecture/adr/0016-dev-sample-built-locally.md)): `make_dev_sample` đọc luồng từ Hugging Face (metadata 21,06 GB, review 63,37 GB), lọc từng dòng, chỉ ghi phần giữ lại; mỗi file nguồn là một phân vùng để chạy lại được. Lần chạy 24/12/2026: ~22 phút, đọc 6.634.086 metadata và 132.109.833 review; giữ 20.000 sản phẩm (744 nhánh danh mục), 25.507.627 tương tác, 930.849 review hiển thị; `data/dev` 1,9 GB.

### 4.3 Hành vi theo phiên (REES46 → tập con)
Giữ phương pháp của bản cũ, đổi đích:
1. Bảng tay `configs/data/rees46_amazon_category_map.csv`: `category_code` REES46 → nhánh danh mục Amazon trong tập con (`electronics.smartphone` → Cell Phones/…/Smartphones, `appliances.kitchen.*` → Home_and_Kitchen/…).
2. Trong mỗi cặp danh mục: ánh xạ theo **phân vị giá**, ưu tiên cùng brand. Cho phép nhiều-một.
3. Bảng `silver.rees46_product_map(rees46_product_id, parent_asin, method, price_pct_gap)`.
4. Nhóm hàng catalog không có (tủ lạnh, máy giặt, giày dép, đồ xây dựng…) thì **bỏ**, không ép vào danh mục gần giống.

**Kết quả backfill 24/12/2026** (tháng 11/2019, đọc luồng 67.501.979 event, giữ trọn 5% người dùng = 3.360.730 event của 183.983 người; nguồn: [REES46](https://rees46.com)):

| | Trước ánh xạ | Sau ánh xạ |
|---|---|---|
| Event (đã bỏ 4.857 dòng trùng) | 3.355.873 | 1.768.546 (**giữ 52,7%**) |
| Phiên | 680.459 | 406.327 |
| Phiên có thêm giỏ | 12,68% | 13,37% |
| Phiên có mua | 5,52% | 6,05% |

- Phần rơi: 1.094.766 dòng không có `category_code`, còn lại là nhóm hàng catalog không có.
- Phễu **có lệch** vì các nhóm bị bỏ có tỉ lệ mua thấp hơn; bản thân việc đổi ID không làm đổi phễu.
- Độ phủ: 2.436/20.000 sản phẩm có hành vi (**12,2%**). 28.308 sản phẩm REES46 dồn vào chừng đó sản phẩm, nên dữ liệu này không dùng để đánh giá độ phổ biến từng món.
- REES46 dùng cho **funnel, simulator, mô hình phiên**; **không** dùng làm nguồn chính cho gợi ý cá nhân hóa (đã có tương tác Amazon thật) → giảm ảnh hưởng của ánh xạ nhiều-một.

### 4.4 ViSpamReviews
Tải từ GitHub của tác giả → `bronze.vispam_reviews` → Silver (che SĐT/email/link). Dùng cho: huấn luyện/đánh giá phân loại spam tiếng Việt (fraud-detection), tập đánh giá PhoBERT.

### 4.5 Bảng dữ liệu (Iceberg)
| Tầng | Bảng |
|---|---|
| Bronze | `amazon_reviews`, `amazon_meta`, `rees46_raw`, `vispam_reviews` |
| Silver | `products` (3 danh mục), `reviews`, `catalog_subset`, `rees46_product_map`, `behavior_events` (`source{amazon_review|rees46_backfill|live}`), `vispam_clean` |
| Gold | `dim_product`, `dim_category`, `dim_store`, `dim_date`, `dim_customer` (chỉ ID giả), `fct_reviews`, `fct_user_item_interactions`, `fct_daily_product_demand`, `fct_sessions`, `fct_funnel_daily` |

### 4.6 Đưa hành vi vào hệ thống (giữ từ bản cũ)
1. **Backfill lịch sử** (Spark batch, `make rees46`) vào Iceberg, **không** qua Kafka: `silver.rees46_product_map`, `silver.behavior_events`, `gold.fct_sessions`, `gold.fct_funnel_daily`. Chạy lại thì chỉ thay phần `source = rees46_backfill`. Offset mọi topic Kafka trước và sau khi chạy giống nhau (US-1.14 AC3).
2. **Simulator sống** (`tools/simulator/`): phát lại phiên REES46 đã ánh xạ bằng cách **gọi API thật** (search, xem, thêm giỏ, checkout) với tốc độ cấu hình được; event có `simulated=true`. `make simulated-users` (một lần), rồi `make simulate ARGS="--rate 5 --minutes 10"`.
   - Phiên có thêm giỏ hoặc mua dùng tài khoản `sim-0001…0100`; phiên chỉ xem là khách vãng lai. Token do client Keycloak `simulator` cấp với `sub` = tên tài khoản, nên đơn hàng cũng nhận ra được là mô phỏng.
   - REES46 không có truy vấn tìm kiếm. Câu gõ và việc bấm kết quả là **giả định** trong `tools/simulator/src/simulator/behavior.py`: khách tìm một món cụ thể, xem từ trên xuống, dễ bấm món đúng danh mục, dừng ở lần bấm đầu. Đây là mô hình tầng (cascade) mà Craswell và cộng sự thấy khớp nhất ở các vị trí đầu, cộng thêm giảm chú ý theo vị trí `1/(1 + 0,35·i)`. Hệ số chọn tay, chưa khớp với dữ liệu thật, nên kết quả A/B mô phỏng không suy ra được hành vi người dùng.
   - Chờ giữa hai thao tác bị chặn ở 5 giây, nên thời lượng phiên mô phỏng không dùng để phân tích.
   - Dashboard Grafana "Sàn — phễu mua hàng" (`commerce_funnel.json`) lọc được người thật / mô phỏng.

### 4.7 Kiểm tra (Great Expectations + báo cáo)
| Kiểm tra | Ngưỡng |
|---|---|
| Tập con: mọi sản phẩm có tiêu đề, ≥ 3 tính năng, ≥ 1 ảnh, `price_cents` > 0 | 100% |
| REES46: tỉ lệ event giữ lại sau ánh xạ danh mục | Báo cáo |
| REES46: phễu view → cart → purchase trước/sau | Báo cáo cả hai (lệch do bỏ nhóm hàng, xem 4.3) |
| Review: khử trùng, `parent_asin` tồn tại trong meta | 100% |

## 5. ML/AI (lớp 3)
- Recsys, forecast, fraud, uplift dùng tầng 1/Gold; phục vụ trên tầng 2 (cùng `parent_asin`).
- **Giới hạn phải ghi trong báo cáo:** nội dung sản phẩm là tiếng Anh; review là của người mua Amazon (không phải Việt Nam); giá là giá USD chụp một thời điểm; hành vi phiên REES46 vẫn ánh xạ nhiều-một; review là **tín hiệu thay** cho mua hàng (không phải mọi người mua đều review).

## 6. Vận hành (lớp 4)
- DAG Airflow: `amazon_ingest` (chạy tay theo danh mục), `catalog_subset`, `rees46_backfill`, `vispam_ingest`. Gỡ DAG `tiki_crawl`.
- **Nơi lưu và chạy ([ADR-0014](../architecture/adr/0014-data-platform-on-aws.md)):** Bronze/Silver/Gold đầy đủ ở `s3://${project_name}-lakehouse/` (region `ap-southeast-1`), Iceberg giữ JDBC catalog trên RDS. Job nặng chạy trong container trên EC2 spot cùng region; tải từ S3 xuống EC2 cùng region không mất phí truyền dữ liệu.
- **Hai môi trường, một code:** `DATA_ENV=aws` dùng dữ liệu đầy đủ; `DATA_ENV=dev` dùng mẫu trên MinIO ở máy dev (tập con 20.000 sản phẩm cùng review của chúng, cộng 1% user chọn theo băm `user_id`). Mẫu do `make_dev_sample` tạo: trên AWS khi có, hoặc thẳng trên máy local (ADR-0016).
- **Chịu được spot bị thu hồi:** ghi theo phân vùng (danh mục, năm) hoặc theo lô; mỗi phân vùng là một commit Iceberg; chạy lại thì bỏ qua phần đã xong.
- **Sau này chuyển sang EMR Serverless** (ADR-0014 bước 2): mỗi job là script `spark-submit` độc lập, nhận đường dẫn/catalog qua tham số.
- Dung lượng: 3 danh mục chiếm một phần của 750 GB tổng — đo ở lần nạp đầu, ghi lại vào đây và COST.md.

## 7. Bảo mật, quyền riêng tư, giấy phép
- `user_id` Amazon là định danh mờ → băm lại với salt; review có thể chứa thông tin cá nhân trong nội dung → bộ lọc che trước khi hiển thị.
- ViSpamReviews là review người thật trên sàn VN → che SĐT, email, link; chỉ dùng huấn luyện/đánh giá, không hiển thị trên storefront.
- **Giấy phép (kiểm trước khi demo công khai):**
  - Trang Amazon Reviews 2023 không ghi giấy phép, chỉ có thông báo bản quyền của McAuley Lab ([trang dataset](https://amazon-reviews-2023.github.io/) 📗).
  - Trang arXiv của ViSpamReviews ghi giấy phép CC BY-NC-SA 4.0 cho bài báo, không ghi giấy phép riêng cho dữ liệu ([arXiv](https://arxiv.org/abs/2207.14636) 📘).
  - Ảnh sản phẩm là URL của Amazon → chỉ dùng demo cục bộ/riêng tư; demo công khai dùng ảnh placeholder.

## 8. Phương án đã cân nhắc
- Dịch catalog sang tiếng Việt: loại, xem ADR-0015.
- Dùng review Amazon dịch làm dữ liệu huấn luyện NLP tiếng Việt: loại — văn bản dịch máy không phản ánh cách người Việt viết; dùng ViSpamReviews.

## 9. Câu hỏi mở
- Kích thước mẫu dev (1% user) có đủ để chạy thử recsys trên máy dev không? Đo khi có mẫu.

## 10. Nguồn
[Amazon Reviews 2023 — Hugging Face](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023) 📗 · [Amazon Reviews 2023 — trang dataset](https://amazon-reviews-2023.github.io/) 📗 · [asin và parent_asin](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/discussions/2) 📘 · [ViSpamReviews (arXiv)](https://arxiv.org/abs/2207.14636) 📘 · [YDB — REES46](https://ydb-platform--ydb.viewer.diplodoc.com/en/analyst/datasets/ecommerce) 📘 · [S3 — phí truyền dữ liệu](https://docs.aws.amazon.com/AmazonS3/latest/userguide/aws-billing-reports.html) 📗.

Bài gốc: [Hou và cộng sự, 2024](https://arxiv.org/abs/2403.03952) 📙 (Amazon Reviews 2023) · [Craswell và cộng sự, WSDM 2008](https://www.microsoft.com/en-us/research/?p=156688) 📙 (mô hình bấm theo vị trí).
