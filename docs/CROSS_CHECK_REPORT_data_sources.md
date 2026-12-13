# Báo cáo đối chiếu — Đổi nguồn dữ liệu (ADR-0012)

> Trạng thái: Final · Ngày: 13/12/2026 · Phạm vi: bỏ Tiki, chuyển sang Amazon Reviews 2023 + REES46 + ViSpamReviews; mọi tài liệu bị ảnh hưởng (89 file)

## 1. Quyết định của chủ dự án
- Dữ liệu Tiki đã crawl không đủ tốt; không crawl thêm.
- Chọn **phương án B**: giao diện tiếng Việt, catalog dịch máy từ Amazon Reviews 2023.
- Lấy **full** dữ liệu ở tầng ML cho 3 danh mục (`Electronics`, `Cell_Phones_and_Accessories`, `Home_and_Kitchen`); catalog storefront **20.000 sản phẩm** dịch tiếng Việt; ViSpamReviews cho NLP tiếng Việt.
- Không dịch toàn bộ: metadata toàn bộ dataset ~30,78 tỷ token — không khả thi.

## 2. Đã làm trước khi viết
| Câu hỏi | Nguồn đọc |
|---|---|
| Quy mô, trường dữ liệu, giấy phép của Amazon Reviews 2023 | Trang dataset, trang Hugging Face (số liệu theo danh mục, 750 GB, không ghi giấy phép) |
| `parent_asin` và `asin` | Thảo luận của tác giả trên Hugging Face: `parent_asin` để nối metadata, `asin` là biến thể cỡ/màu |
| ViSpamReviews | arXiv 2207.14636: nhị phân + đa lớp, PhoBERT 86,89% / 72,17% macro-F1, dữ liệu trên GitHub, không ghi giấy phép riêng cho dữ liệu |
| Dịch local | VinAI Translate en2vi: 448M tham số, AGPL-3.0 |
| Thay thế khác | Amazon-M2 (có phiên + thuộc tính, không tiếng Việt, không review) — loại |

## 3. Tài liệu đã thay đổi
| Loại | Tài liệu | Thay đổi chính |
|---|---|---|
| Mới | ADR-0012 | Quyết định nguồn dữ liệu (Accepted) |
| Viết lại + đổi tên | `data-foundation-rees46` → **`data-foundation`** | Ba tầng dữ liệu; chọn tập con; dịch (bảo vệ mã model/số, so VinAI vs LLM trên 200 mẫu); REES46 chỉ còn lo hành vi phiên; giấy phép |
| Design doc | catalog | `parent_asin` = sản phẩm; cây danh mục Amazon; `store` → seller; `details` → thuộc tính; tồn kho sinh mô phỏng; giá USD × tỉ giá cố định |
| | search | Thêm `tsv_en` trên tiêu đề gốc; bộ đánh giá truy vấn tiếng Việt, báo riêng lỗi do dịch |
| | review | Nạp review Amazon (≤ 50/sản phẩm), dịch 5 review/sản phẩm; sentiment theo ngôn ngữ, không chạy PhoBERT trên bản dịch |
| | catalog-enrichment | Nhiệm vụ đổi thành chuẩn hóa `details` + trích phần thiếu; **eval tự động** bằng cách giấu `details` rồi trích |
| | fraud-detection | Nhãn nội dung thật từ ViSpamReviews (PhoBERT spam classifier); nhãn chèn chỉ còn cho tấn công theo nhóm |
| | recsys-v2 | Train trên tương tác Amazon thật; `bought_together` cho `cart.complements`; REES46 chỉ cho mô hình phiên |
| | demand-forecast | Số review/ngày làm tín hiệu thay cho lượng bán (chuỗi nhiều năm); không có lịch sử giá |
| | agent-eval | Bộ 100 câu phải viết lại; KB chính sách tự viết thay trang chính sách Tiki |
| | storefront-ui, seller-center, data-agent, repo-restructure | Nhãn "Bản dịch máy"; seller từ `store`; Gold dựng lại; gỡ crawler/DAG/dbt Tiki |
| Nền | ARCHITECTURE_V2 | Mục 4 (catalog, nlp), 13, 20, 21 (#8), C4 context, rủi ro R4 + R6 mới, nợ T6 + T7 mới |
| | ROADMAP, GLOSSARY, DATA_PRIVACY, SECRETS, COST, EVAL_PLAN, ADR log, CLAUDE.md | Đồng bộ nguồn mới, thuật ngữ mới, ngân sách dịch, eval mới |
| PRD | Lát 1 | US-1.4 (nhãn bản dịch), US-1.14 (AC4–AC5 về tập con và chất lượng dịch), đóng câu hỏi crawl, thêm câu hỏi tỉ giá + giấy phép |
| | Lát 3 | US-3.3 eval tự động bằng `details` |
| | Lát 4 | US-4.1 AC5 (ViSpamReviews), US-4.7 (Gold nguồn mới) |

## 4. Mâu thuẫn và cách giải
| # | Vấn đề | Quyết định |
|---|---|---|
| M40 | Mọi tài liệu giả định catalog và review tiếng Việt gốc từ Tiki | Đổi theo ADR-0012; văn bản sản phẩm là **bản dịch máy**, có nhãn và bản gốc |
| M41 | PhoBERT được giả định chạy trên mọi review | Chỉ chạy trên review tiếng Việt thật; review tiếng Anh dùng mô hình riêng (*chưa chọn*) |
| M42 | Recsys phụ thuộc ánh xạ nhiều-một REES46 | Không còn: dùng tương tác Amazon thật; ánh xạ chỉ còn cho phiên/simulator |
| M43 | Bộ eval agent và KB chính sách bám dữ liệu Tiki | Phải viết lại (ghi trong agent-eval) |
| M44 | Amazon không có tồn kho, không có lịch sử giá, giá bằng USD | Tồn kho sinh mô phỏng; giá quy đổi tỉ giá cố định; forecast chỉ có covariate giá từ khi hệ thống chạy |
| M45 | Biến thể: metadata chỉ ở mức `parent_asin` | Giữ một variant mặc định mỗi sản phẩm |

## 5. Kiểm tra tự động
`python scripts/check_docs.py --require-slices 0,1,2,3,4,5` → **89 file · 0 lỗi · 0 cảnh báo** (link sau khi đổi tên doc, PRD ↔ design doc, ADR, thuật ngữ).

## 6. Còn mở
- Chọn mô hình sentiment cho review tiếng Anh.
- Giá trị `USD_VND_RATE`.
- Kiểm giấy phép Amazon Reviews 2023, ViSpamReviews, VinAI Translate (AGPL) trước demo công khai.
- Dung lượng thật của 3 danh mục khi tải và nơi đặt Bronze (máy dev hay S3).

## Bổ sung 13/12/2026 — tiền USD, dữ liệu trên AWS, guest checkout
Quyết định của chủ dự án: giữ giá USD; giữ VNPay và chỉ quy đổi VND lúc thanh toán; dữ liệu đầy đủ trên AWS theo bước A (S3 + EC2 spot) rồi bước C (EMR Serverless); checkout bắt buộc đăng nhập.

| Mã | Xung đột phát hiện | Xử lý |
|---|---|---|
| M40 | Giá USD nhưng VNPay chỉ nhận `vnp_CurrCode=VND` | ADR-0013: quy đổi trong provider `vnpay_sandbox`, lưu `provider_amount` + `fx_rate`; IPN/hoàn tiền so với số đã lưu |
| M41 | Mọi trường `*_vnd` (catalog, checkout-saga, payment-sim, identity, delegation, promotion, forecast, search, tracking) | Đổi sang `*_cents`; API_GUIDELINES, CLAUDE.md, DESIGN_SYSTEM theo |
| M42 | Ví dụ giá kiểu "dưới 2 triệu", "500k" không còn hợp với giá USD | Đổi ví dụ trong search, PRD lát 1–2, delegation, agent-eval, PRFAQ, PERSONAS; search hiểu "dưới $50", "50 đô", "under 50" |
| M43 | Ví dụ mực in HP 680 và "áo khoác đi Đà Lạt" không thuộc 3 danh mục Amazon đã chọn (sót từ đợt đổi nguồn) | Đổi sang lõi lọc nước (Home_and_Kitchen) và nồi chiên không dầu |
| M44 | data-foundation chỉ ghi "đặt Bronze trên S3 hoặc ổ ngoài" | ADR-0014 + data-foundation mục 6: S3 đầy đủ, EC2 spot cùng region, mẫu dev trên MinIO, job chạy lại được khi spot bị thu hồi |
| M45 | Bucket lakehouse bật versioning: ghi đè Bronze/Silver sẽ giữ phiên bản cũ | COST 3b: thêm lifecycle rule xóa phiên bản cũ |
| M46 | Guest checkout còn để mở ở PRD lát 1 và storefront-ui | Đánh dấu đã quyết: bắt buộc đăng nhập, guest checkout ở backlog |

Kiểm tra tự động sau sửa: 92 file, 0 lỗi, 0 cảnh báo.
