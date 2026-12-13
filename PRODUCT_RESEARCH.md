# Nghiên cứu mở rộng: Bài toán sản phẩm → Cách các công ty lớn giải → Áp dụng cho dự án

> Ngày lập: 12/12/2026 · Đi kèm `REFACTOR_PLAN.md` và `PROBLEM_FRAMING.md`
> **Cách làm:** đọc trọn từng bài gốc (blog kỹ thuật, paper, tài liệu chính thức), ghi chép theo một khung cố định: *vấn đề sản phẩm → ràng buộc → phương án đã thử / bị loại → giải pháp cuối → con số đo được → bài học*. Nguồn mới và nguồn gốc của chính công ty được ưu tiên.
> **Mức độ đọc** ghi ở bảng nguồn cuối file: 📗 đọc trọn · 📘 đọc một phần (paper dài, bị cắt) · 📙 chỉ abstract / trích đoạn · 📰 thông cáo / báo chí (tuyên bố của công ty, chưa kiểm chứng độc lập).
> Mã `[R#]` bấm được, dẫn thẳng tới nguồn.

---

## Mục lục
0. [Tóm tắt: 10 bài học xuyên suốt](#0-tóm-tắt-10-bài-học-xuyên-suốt)
1. [Bản đồ sản phẩm của một sàn TMĐT](#1-bản-đồ-sản-phẩm-của-một-sàn-tmđt)
2. [Nền móng bắt buộc: dữ liệu hành vi thật](#2-nền-móng-bắt-buộc-dữ-liệu-hành-vi-thật)
3. [Bài toán A — Tìm kiếm sản phẩm & hiểu truy vấn](#3-bài-toán-a--tìm-kiếm-sản-phẩm--hiểu-truy-vấn)
4. [Bài toán B — Catalog thông minh: chuẩn hóa, làm giàu, gom sản phẩm](#4-bài-toán-b--catalog-thông-minh-chuẩn-hóa-làm-giàu-gom-sản-phẩm)
5. [Bài toán C — Niềm tin: chống review giả & gian lận](#5-bài-toán-c--niềm-tin-chống-review-giả--gian-lận)
6. [Bài toán D — Dự báo nhu cầu & tối ưu khuyến mãi](#6-bài-toán-d--dự-báo-nhu-cầu--tối-ưu-khuyến-mãi)
7. [Bài toán E — Gợi ý thế hệ mới (foundation model)](#7-bài-toán-e--gợi-ý-thế-hệ-mới-foundation-model)
8. [Bài toán F — Agent (trọng tâm)](#8-bài-toán-f--agent-trọng-tâm)
9. [Bài toán G — LLM cho tiếng Việt / Đông Nam Á](#9-bài-toán-g--llm-cho-tiếng-việt--đông-nam-á)
10. [Lộ trình đề xuất theo ngân sách (API trước, local sau)](#10-lộ-trình-đề-xuất-theo-ngân-sách-api-trước-local-sau)
11. [Giới hạn của bản nghiên cứu này](#11-giới-hạn-của-bản-nghiên-cứu-này)
12. [Nguồn](#12-nguồn)

---

## 0. Tóm tắt: 10 bài học xuyên suốt

Các bài học dưới đây lặp lại ở nhiều công ty khác nhau, nên đáng tin hơn bài học của một công ty riêng lẻ.

| # | Bài học | Ai đã làm vậy |
|---|---|---|
| 1 | **Luật/heuristic trước, LLM chỉ cho ca khó.** Phần lớn dữ liệu xử lý được bằng quy tắc; LLM dành cho phần mơ hồ. | Shopify gom sản phẩm: chỉ một phần nhỏ shop cần LLM [R8](https://shopify.engineering/catalog-clustering); Walmart chỉ đưa câu truy vấn đuôi dài sang neural retrieval [R4](https://arxiv.org/pdf/2412.04637); Instacart chỉ ~2% truy vấn cần suy luận real-time [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms) |
| 2 | **Offline/cache cho phần đầu, model nhỏ real-time cho phần đuôi.** | Instacart: LLM lớn chạy offline + cache cho truy vấn phổ biến, Llama-3-8B fine-tune cho truy vấn hiếm [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms) |
| 3 | **Chưng cất (distill) LLM lớn → model nhỏ** để giảm chi phí khi chạy quy mô lớn. | Walmart [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html), Shopify [R7](https://shopify.engineering/option-standardization), Instacart [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms) |
| 4 | **Tách "đề xuất" và "kiểm tra"** (writer + editor, propose + critique). | Walmart extract + QC [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html); Shopify propose + critique [R8](https://shopify.engineering/catalog-clustering), 4 LLM judge [R7](https://shopify.engineering/option-standardization) |
| 5 | **LLM-judge chỉ đáng tin sau khi hiệu chỉnh với người** (đo độ đồng thuận). | Shopify Sidekick: Kappa từ ~0,02 lên 0,61 so với trần người 0,69 [R22](https://shopify.engineering/building-production-ready-agentic-systems); Shopify catalog: đồng thuận 90–95% [R7](https://shopify.engineering/option-standardization) |
| 6 | **Bộ test lấy từ dữ liệu thật + người gán nhãn**, không tự bịa "golden set". | Shopify GTX [R22](https://shopify.engineering/building-production-ready-agentic-systems), Uber golden SQL từ log thật [R23](https://www.uber.com/en-us/blog/query-gpt/) |
| 7 | **Ràng buộc đầu ra có cấu trúc** (JSON schema động, enum ID) thay cho regex + retry. | Shopify clustering [R8](https://shopify.engineering/catalog-clustering) |
| 8 | **Đo độ ổn định, không chỉ trung bình.** Agent đúng 1 lần chưa đủ; phải đúng mọi lần. | τ-bench: pass^8 của gpt-4o rơi dưới 25% dù pass^1 ~61% ở retail [R18](https://arxiv.org/pdf/2406.12045) |
| 9 | **Đơn giản trước, agent sau; ít tool, ranh giới rõ.** | Anthropic [R20](https://www.anthropic.com/engineering/building-effective-agents); Shopify: >50 tool thì khó suy luận, nên tránh multi-agent sớm [R22](https://shopify.engineering/building-production-ready-agentic-systems) |
| 10 | **Người dùng duyệt trước khi agent hành động.** Hành động có tác dụng thật luôn cần xác nhận. | Amazon Seller Assistant chỉ làm sau khi người bán duyệt [R21](https://www.aboutamazon.com/news/innovation-at-amazon/seller-assistant-agentic-ai); AP2 dùng "mandate" có chữ ký [R26](https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol); τ-bench bắt agent xin "yes" trước khi sửa DB [R18](https://arxiv.org/pdf/2406.12045) |

---

## 1. Bản đồ sản phẩm của một sàn TMĐT

Muốn "clone" một sàn thật, nên nghĩ theo **3 phía của marketplace**. Mỗi phía có bài toán sản phẩm riêng.

| Phía | Bài toán sản phẩm | Sản phẩm tham chiếu (đã đọc) | Repo hiện có? |
|---|---|---|---|
| **Người mua** | Tìm thấy đúng món (tìm kiếm) | Amazon [R3](https://arxiv.org/pdf/1907.00937), Walmart [R4](https://arxiv.org/pdf/2412.04637), Instacart [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms), [R2](https://company.instacart.com/tech-innovation/how-instacart-built-a-modern-search-infrastructure-on-postgres) | ❌ Chỉ có search keyword trong tool của agent |
| | Được gợi ý đúng món | Netflix FM [R15](https://netflixtechblog.com/foundation-model-for-personalized-recommendation-1a0bd8e02d39) (xem thêm `PROBLEM_FRAMING.md`) | ✅ Two-Tower, SASRec, LTR |
| | Được giúp quyết định & mua hộ | Rufus → Alexa for Shopping [R16](https://www.amazon.science/blog/the-technology-behind-amazons-genai-powered-shopping-assistant-rufus), [R17](https://www.aboutamazon.com/news/retail/alexa-for-shopping-ai-assistant), Buy for Me [R28](https://www.aboutamazon.com/news/retail/amazon-shopping-app-buy-for-me-brands) | 🟡 Có chatbot RAG, chưa hành động |
| | Tin được review | Amazon fake review [R9](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon), review highlights [R32](https://www.aboutamazon.com/news/amazon-ai/amazon-improves-customer-reviews-with-generative-ai) | 🟡 Có sentiment, chưa có chống giả |
| **Người bán** | Quản lý tồn kho, giá, khuyến mãi | Amazon Seller Assistant [R21](https://www.aboutamazon.com/news/innovation-at-amazon/seller-assistant-agentic-ai), Shopify Sidekick [R22](https://shopify.engineering/building-production-ready-agentic-systems) | ❌ |
| | Đăng sản phẩm đủ thuộc tính | Walmart [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html), Shopify [R6](https://shopify.engineering/leveraging-multimodal-llms) | ❌ |
| **Nền tảng / vận hành** | Catalog sạch, chuẩn hóa | Shopify [R6](https://shopify.engineering/leveraging-multimodal-llms), [R7](https://shopify.engineering/option-standardization), [R8](https://shopify.engineering/catalog-clustering) | ❌ |
| | Chống gian lận | AWS GraphStorm [R10](https://aws.amazon.com/blogs/machine-learning/modernize-fraud-prevention-graphstorm-v0-5-for-real-time-inference), eBay BRIGHT [R11](https://arxiv.org/abs/2205.13084) | ❌ |
| | Dự báo nhu cầu, phân bổ khuyến mãi | Chronos-2 [R13](https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting), Amazon uplift [R14](https://arxiv.org/pdf/2409.13847) | ❌ |
| | Hỏi dữ liệu bằng ngôn ngữ tự nhiên | Uber QueryGPT [R23](https://www.uber.com/en-us/blog/query-gpt/) | ❌ (đã có dbt Gold — nền rất tốt) |
| | Mở sàn cho agent bên ngoài mua hàng | ACP [R24](https://openai.com/index/buy-it-in-chatgpt/), [R25](https://stripe.com/blog/developing-an-open-standard-for-agentic-commerce), AP2 [R26](https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol), UCP [R27](https://www.shopify.com/news/ai-commerce-at-scale) | 🟡 Có `mcp_server.py` |

**Nhận xét:** dự án hiện mạnh ở phía *người mua – gợi ý* và *hạ tầng dữ liệu*, còn trống gần hết phía *người bán* và *vận hành*. Đây là nơi agent tạo giá trị rõ nhất (mục 8).

---

## 2. Nền móng bắt buộc: dữ liệu hành vi thật

**Vấn đề:** hành vi khách hàng (xem, giỏ, mua) trong dự án đang **giả lập**. Mọi bài toán gợi ý, tìm kiếm, dự báo, uplift, gian lận đều cần hành vi thật. Đo trên dữ liệu giả thì con số không có ý nghĩa.

**Các công ty lớn huấn luyện trên log hành vi thật**, và tín hiệu phân tầng rất quan trọng:
- Walmart chấm điểm nhãn theo mức: mua 8–10, click 5–7, chỉ hiển thị 2–4, negative 0; tách nhãn mua và click là quan trọng cho chất lượng retrieval [R4](https://arxiv.org/pdf/2412.04637).
- Amazon dùng loss phân biệt 3 loại: đã mua, hiển thị nhưng không mua, ngẫu nhiên [R3](https://arxiv.org/pdf/1907.00937).
- Instacart cảnh báo click/mua là nhãn nhiễu: người tìm "bread" có thể mua chuối [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms).

**Đề xuất bộ dữ liệu công khai (đã kiểm tra trang gốc):**

| Bộ dữ liệu | Có gì | Dùng cho bài toán |
|---|---|---|
| **REES46 multi-category store** [R31](https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store) | ~285 triệu sự kiện, 7 tháng (10/2019–4/2020), các loại `view`, `cart`, `remove_from_cart`, `purchase`; cột `user_id`, `user_session`, `product_id`, `category_code`, `brand`, `price`. Dùng miễn phí, chỉ cần ghi nguồn. | Gợi ý session, dự báo nhu cầu (có giá theo thời gian), funnel, chống gian lận (bất thường hành vi) |
| **Amazon Reviews 2023** (McAuley Lab) [R30](https://amazon-reviews-2023.github.io) | 571,54 triệu review, 48,19 triệu sản phẩm, 33 nhóm; review có `verified_purchase`, `helpful_vote`; metadata có giá, mô tả, ảnh, `bought_together`; có split chuẩn cho benchmark recsys | Review highlights, trích xuất thuộc tính, tìm kiếm ngữ nghĩa, gợi ý mua kèm |
| **Dữ liệu Tiki tự crawl** (đang có) | Sản phẩm + review **tiếng Việt** thật | Giữ cho NLP tiếng Việt, RAG chính sách, demo |

**Cách kết hợp hợp lý (đề xuất của tôi):** giữ Tiki cho mọi thứ liên quan tiếng Việt; dùng REES46 cho mọi thứ liên quan hành vi; ghi rõ trong README phần nào dữ liệu thật, phần nào giả lập. Không trộn ID giữa các bộ.

---

## 3. Bài toán A — Tìm kiếm sản phẩm & hiểu truy vấn

### Vấn đề sản phẩm
Khách gõ truy vấn ngắn, mơ hồ, sai chính tả. Tìm kiếm theo từ khóa bỏ sót các món "cùng nghĩa khác chữ"; tìm kiếm ngữ nghĩa thì dễ trả món sai. Tìm kiếm là kênh mua chính của một sàn, nhưng repo chưa có.

### Vì sao tìm kiếm sản phẩm khó hơn tìm kiếm web (theo Amazon [R3](https://arxiv.org/pdf/1907.00937))
- Truy vấn ngắn hơn; dữ liệu mua thưa hơn click, nên model học theo tỉ lệ chuyển đổi dễ ưu tiên **phụ kiện** (ốp lưng) hơn **món chính** (điện thoại).
- Một phiên có nhiều ý định (TV + phụ kiện + món thêm cho đủ freeship).
- Truy vấn thường cần đủ mọi từ hoặc từ đồng nghĩa; precision và recall đánh đổi gắt.

Walmart bổ sung: tiêu đề sản phẩm ngắn và hiếm khi trùng lặp, nên retrieval khó hơn web; lệch từ vựng nặng nhất ở truy vấn đuôi dài [R4](https://arxiv.org/pdf/2412.04637).

### Ngành giải thế nào

**Amazon — Semantic Product Search (KDD 2019) [R3](https://arxiv.org/pdf/1907.00937)**
- Mạng Siamese dùng chung embedding cho truy vấn và sản phẩm; **average pooling** chỉ kém LSTM/GRU dưới 0,5% nhưng rẻ hơn.
- Loss hinge 3 phần: đã mua / hiển thị không mua / ngẫu nhiên. Recall@100: BCE 0,586 → loss 3 phần 0,735.
- Token hóa: unigram + bigram + char-trigram + **hash cho từ ngoài từ điển** → Recall@100 0,794, MAP 0,745 (chỉ unigram: 0,735 / 0,664).
- Ghép thuộc tính sản phẩm thành một "túi từ" cho recall cao hơn ~5% so với embed từng thuộc tính; self-attention và positional encoding **không** giúp.
- Online: tăng chuyển đổi và doanh thu ở 3 nhóm hàng, nhưng **precision là thách thức chính** → phải thêm heuristic và guardrail ở tầng ranking trước khi lên production.

**Walmart — Semantic Retrieval (KDD 2022) [R4](https://arxiv.org/pdf/2412.04637)**
- **Hybrid:** inverted index + ANN; **chỉ truy vấn đuôi dài mới đi qua neural retrieval**; một bước "recall federation" gộp và khử trùng kết quả, rồi re-rank bằng GBDT với cosine là một feature.
- Two-tower BERT/DistilBERT; input là tiêu đề + thuộc tính có token tiền tố riêng; loss sampled softmax (pointwise/pairwise kém hơn).
- Hard negative khai thác kiểu ANCE qua nhiều vòng, lọc theo loại sản phẩm + độ trùng token. Bộ lọc dùng teacher cross-encoder lại kém nhất.
- **Giảm chi phí:** chiếu 768 → 256 chiều (đạt ~99% recall@20 so với tìm chính xác, ~13 ms); DistilBERT làm P99 tăng gấp đôi → chuyển lookup embedding ra hashmap, padding cố định, chạy trên T4.
- Thêm mô tả sản phẩm **không** tăng recall, còn thêm nhiễu.

**Instacart — hạ tầng hybrid trên Postgres (2025) [R2](https://company.instacart.com/tech-innovation/how-instacart-built-a-modern-search-infrastructure-on-postgres)**
- Vấn đề cũ: Elasticsearch quá tải vì cập nhật giá/tồn kho liên tục; text và vector ở 2 hệ riêng → phải lấy dư rồi lọc sau; FAISS không lọc được theo thuộc tính lúc truy xuất.
- Đã cân nhắc Milvus/Pinecone/LanceDB; chọn **pgvector trong Postgres** để gộp một chỗ và dùng **tồn kho real-time làm bộ lọc trước**.
- Kết quả: khối lượng ghi giảm ~10 lần, nhanh ~2 lần; pgvector hơi chậm hơn FAISS ở retailer lớn nhưng recall tốt hơn; A/B: **giảm 6% tìm kiếm không có kết quả**.

**Instacart — Intent Engine: hiểu truy vấn bằng LLM (11/2025) [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms)**
- Ràng buộc: mục tiêu ~300 ms, LLM có sẵn mất ~700 ms trên A100; nhãn nhiễu; đuôi dài vô hạn.
- Cách cũ thất bại: FastText trả nhãn phẳng, không có kiến thức thế giới (không hiểu "vegan roast"); một prompt viết lại chung chung quá mơ hồ ("1% milk" → "one percent milk").
- **Giải pháp:** (1) RAG lấy top-K category hay chuyển đổi → LLM re-rank → guardrail embedding loại cặp lệch nghĩa; (2) 3 prompt chuyên biệt cho viết lại truy vấn (thay thế / rộng hơn / đồng nghĩa); (3) "teacher" chạy offline + cache cho truy vấn phổ biến, "student" Llama-3-8B LoRA cho truy vấn hiếm.
- Kết quả: model 8B fine-tune ngang model lớn (F1 95,7% vs 95,8%); online: độ sâu cuộn giảm 6%, **khiếu nại ở truy vấn đuôi giảm 50%**; chỉ 2% truy vấn cần suy luận real-time. FP8 bị loại vì giảm recall.
- Thứ tự hiệu quả họ rút ra: **fine-tuning > context engineering (RAG) > prompting**.

### Áp dụng cho dự án (đề xuất)
| Bước | Việc | Ghi chú |
|---|---|---|
| 1 | **Baseline từ khóa**: BM25 qua Postgres full-text hoặc OpenSearch | Theo Rule #1 của Google trong `PROBLEM_FRAMING.md` |
| 2 | **Hybrid** như Instacart [R2](https://company.instacart.com/tech-innovation/how-instacart-built-a-modern-search-infrastructure-on-postgres): thêm pgvector, lọc tồn kho trước khi tìm vector | Repo đã có Postgres (RDS) + embedding tiếng Việt → tận dụng được |
| 3 | Re-rank bằng LTR với cosine là feature, như Walmart [R4](https://arxiv.org/pdf/2412.04637) | Repo đã có XGBoost LTR |
| 4 | Hiểu truy vấn bằng LLM: chạy **offline qua API** cho truy vấn phổ biến, lưu cache; truy vấn hiếm dùng model nhỏ | Khớp ngân sách của bạn |
| 5 | Đo: Recall@K, NDCG@K, tỉ lệ zero-result, p95 latency | Zero-result là metric Instacart dùng [R2](https://company.instacart.com/tech-innovation/how-instacart-built-a-modern-search-infrastructure-on-postgres) |

**Riêng tiếng Việt (suy luận của tôi, chưa có nguồn đọc trọn):** người dùng hay gõ không dấu ("dien thoai"), viết tắt, teencode. Nên chuẩn hóa dấu ở cả index lẫn truy vấn và giữ char n-gram; hash token ngoài từ điển như Amazon [R3](https://arxiv.org/pdf/1907.00937) phù hợp với kiểu nhiễu này.

---

## 4. Bài toán B — Catalog thông minh: chuẩn hóa, làm giàu, gom sản phẩm

### Vấn đề sản phẩm
Người bán nhập dữ liệu tự do: thiếu thuộc tính, sai danh mục, cùng một món đăng nhiều cách. Hậu quả: tìm kiếm, bộ lọc, gợi ý và **agent mua hộ** đều sai. Walmart lấy ví dụ: tìm đầm cocktail đỏ tươi lại ra đầm maxi xanh hoàng gia [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html). Shopify nói rõ dữ liệu bẩn làm hỏng tìm kiếm ngữ nghĩa, bộ lọc, phát hiện trùng và agent mua sắm [R6](https://shopify.engineering/leveraging-multimodal-llms).

### Ngành giải thế nào

**Walmart — LLM quản lý catalog (5/2025) [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html)**
- 2 bước: một LLM **trích xuất** thuộc tính từ text + ảnh; một LLM khác, huấn luyện trên dữ liệu người đã kiểm, **kiểm tra chất lượng** (writer + editor).
- Thuộc tính có độ chính xác vượt ngưỡng (~90–95% tùy thuộc tính) mới được đưa thẳng vào catalog.
- Chưng cất từ LLM lớn sang model mã nguồn mở nhỏ; LoRA, lượng tử hóa, train 1 epoch để giữ kiến thức chung.
- Hai loại benchmark có version và không trùng dữ liệu train: riêng cho từng LLM, và độc lập với LLM.
- Bài viết **không** công bố con số định lượng.

**Shopify — Global Catalogue bằng LLM đa phương thức (7/2025) [R6](https://shopify.engineering/leveraging-multimodal-llms)**
- 4 tầng: nền dữ liệu (>10 triệu cập nhật/ngày) → hiểu sản phẩm (phân loại, thuộc tính, ảnh, chuẩn hóa tiêu đề, tóm tắt mô tả và review) → **gom listing trùng** → hợp nhất bản ghi chuẩn.
- Mỗi loại thực thể một vision-LLM fine-tune, làm nhiều tác vụ cùng lúc (tác vụ hỗ trợ nhau). API thương mại quá đắt ở quy mô này. LLaVA 1.5 7B → LLaMA 3.2 11B → Qwen2-VL 7B.
- **Chọn trường ngẫu nhiên khi train** ("selective field extraction"): latency trung vị 2 s → 500 ms, GPU giảm 40%.
- Nhãn train: nhiều LLM đề xuất độc lập, một LLM trọng tài chọn hoặc bỏ phiếu trắng, người xử lý ca khó; active learning từ LLM-judge và đầu ra xác suất thấp.
- Quy mô: ~40 triệu lời gọi LLM/ngày, ~16 tỷ token.

**Shopify — gom listing thành một sản phẩm (6/2026) [R8](https://shopify.engineering/catalog-clustering)**
- Nguyên tắc định nghĩa: *người mua đang mua thứ gì?* Thuộc tính không đổi câu trả lời → biến thể; đổi → sản phẩm khác (vị của bột protein vs màu của sơn).
- **Ưu tiên precision**: đặt ngưỡng precision cứng, tối đa recall dưới ngưỡng đó.
- **Luật trước:** phần lớn shop xử lý được bằng schema, tag, độ giống tiêu đề; chỉ một phần nhỏ cần LLM.
- Chia theo **vùng lân cận** (HNSW, tối đa 200 sản phẩm/chunk) thay vì cả shop hay mẫu ngẫu nhiên; LLM đề xuất → LLM phê bình.
- **JSON schema động** bắt buộc mỗi product ID có một trường, enum ID chống bịa ID; thiết kế schema là "siêu tham số" (làm sạch ký tự non-ASCII tăng recall 8%).

**Shopify — chuẩn hóa tùy chọn sản phẩm (12/2026, mới nhất) [R7](https://shopify.engineering/option-standardization)**
- "Color/Colour/Couleur" phải thành một; "Size" lại có thể là cỡ áo, dung lượng hoặc khối lượng.
- Embedding chỉ để **thu hẹp** ứng viên, LLM mới **quyết định** có tương đương hay không.
- 4 LLM judge (precision/uniqueness cho thuộc tính và giá trị), hiệu chỉnh với chuyên gia tới đồng thuận 90–95%.
- Chỉ điền giá trị thiếu khi **có bằng chứng cho đúng biến thể đó**; không bịa.

**Amazon — review highlights [R32](https://www.aboutamazon.com/news/amazon-ai/amazon-improves-customer-reviews-with-generative-ai)** (📙): đoạn tóm tắt ngắn trên trang sản phẩm, chỉ dùng review từ **lượt mua đã xác minh**, cho phép lọc review theo thuộc tính được nhắc tới.

### Áp dụng cho dự án
| Bước | Việc |
|---|---|
| 1 | Định nghĩa taxonomy + danh sách thuộc tính cho vài ngành hàng Tiki (có thể dựa trên taxonomy mã nguồn mở của Shopify [R7](https://shopify.engineering/option-standardization)) |
| 2 | Job batch gọi API LLM: trích xuất thuộc tính từ tiêu đề/mô tả tiếng Việt → **LLM thứ hai kiểm tra** (theo Walmart [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html)) |
| 3 | Bộ test ~300–500 sản phẩm do bạn gán nhãn tay, tách khỏi dữ liệu train; đo precision/recall theo thuộc tính |
| 4 | Ngưỡng ingest theo thuộc tính; dưới ngưỡng đưa vào hàng đợi duyệt tay |
| 5 | Review highlights chỉ từ review "đã mua" (nếu dữ liệu có), lưu kèm review dẫn chứng |
| 6 | Khi đủ dữ liệu: chưng cất sang model nhỏ chạy local |
| Kết nối | Thuộc tính sạch → bộ lọc tìm kiếm (mục 3), feature cho LTR, tool cho agent (mục 8) |

---

## 5. Bài toán C — Niềm tin: chống review giả & gian lận

### Vấn đề sản phẩm
Review giả làm người mua quyết định sai và làm hại người bán trung thực [R9](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon). Repo đang dùng review để tính sentiment và đưa vào gợi ý; nếu review bị thao túng, gợi ý cũng bị thao túng.

### Ngành giải thế nào

**Amazon — chống review giả [R9](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon)** (📰, tuyên bố của Amazon)
- Mọi review được AI kiểm **trước khi đăng**; phần lớn qua ngay. Chắc chắn giả → chặn/xóa, có thể thu quyền review, khóa tài khoản, kiện. Nghi ngờ nhưng thiếu bằng chứng → **chuyên gia điều tra**.
- Tín hiệu: người bán có chạy quảng cáo hay không, báo cáo lạm dụng, hành vi rủi ro, lịch sử review, tài khoản giả, dấu hiệu review được trả công.
- Mô hình: ML trên dữ liệu nội bộ, LLM/NLP tìm bất thường, **GNN sâu** lập bản đồ quan hệ để bắt cả nhóm.
- Con số công ty công bố: chặn hơn 200 triệu review nghi giả năm 2022.

**AWS GraphStorm v0.5 — GNN real-time (9/2025) [R10](https://aws.amazon.com/blogs/machine-learning/modernize-fraud-prevention-graphstorm-v0-5-for-real-time-inference)**
- Lý do dùng GNN: gian lận có tổ chức giấu trong hành vi từng cá nhân bình thường nhưng để lại dấu vết trong mạng quan hệ (chung thiết bị, địa điểm, phương thức thanh toán).
- Thách thức production: suy luận dưới 1 giây, đồ thị tỷ nút, cập nhật model dễ.
- Pipeline 4 bước: xuất đồ thị từ Neptune → train RGCN 2 lớp → deploy endpoint → lấy mẫu láng giềng k-hop rồi gọi endpoint (vài trăm ms).
- Ví dụ trên bộ IEEE-CIS (~500 nghìn giao dịch, ~3,5% gian lận); metric AUC-ROC có trọng số lớp. Bài **không** công bố độ chính xác.

**eBay/BRIGHT — GNN real-time (2022) [R11](https://arxiv.org/abs/2205.13084)** (📙 abstract)
- Hai vấn đề production: rò rỉ thông tin tương lai trong đồ thị động, và độ trễ.
- Tách suy luận: **embedding thực thể tính theo batch + dự đoán giao dịch real-time**. Precision tăng >2%, P99 giảm >75%.

### Áp dụng cho dự án
| Bước | Việc |
|---|---|
| 1 | Luật + đặc trưng hành vi đơn giản: tần suất review, review ngay sau mua, nhiều tài khoản cùng thiết bị/phiên, văn bản trùng lặp |
| 2 | Model tabular (GBDT) chấm điểm rủi ro mỗi review khi vào Kafka (tận dụng luồng `new_reviews` sẵn có) |
| 3 | Hàng đợi "cần điều tra" + dashboard cho người duyệt (theo luồng của Amazon [R9](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon)) |
| 4 | Nâng cấp: GNN trên đồ thị user–product–session, theo kiểu tách batch/real-time của [R11](https://arxiv.org/abs/2205.13084) |
| Dữ liệu | Không có nhãn thật → **chèn review giả có kiểm soát** vào dữ liệu để đo recall; hoặc dùng IEEE-CIS như AWS [R10](https://aws.amazon.com/blogs/machine-learning/modernize-fraud-prevention-graphstorm-v0-5-for-real-time-inference) cho phần gian lận giao dịch. Ghi rõ đây là đánh giá trên dữ liệu chèn. |
| Kết nối | Review bị nghi giả **không** được đưa vào sentiment / feature gợi ý |

---

## 6. Bài toán D — Dự báo nhu cầu & tối ưu khuyến mãi

### Vấn đề sản phẩm
Người bán cần biết bán được bao nhiêu để nhập hàng; sàn cần biết **phát khuyến mãi cho ai** để tăng doanh thu thật mà không đốt tiền vào khách vốn sẽ mua.

### Ngành giải thế nào

**Chronos (2024) → Chronos-2 (10/2025) [R12](https://arxiv.org/html/2403.07815v3), [R13](https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting)**
- Chronos: chia tỉ lệ + lượng tử hóa chuỗi thời gian thành token, train T5 bằng cross-entropy; dữ liệu tăng cường TSMixup + KernelSynth [R12](https://arxiv.org/html/2403.07815v3). Hạn chế: bỏ qua thông tin thời gian; bin giới hạn khó biểu diễn xu hướng mạnh [R12](https://arxiv.org/html/2403.07815v3).
- Chronos-2 khắc phục điểm yếu lớn nhất: **hỗ trợ đa biến và covariate**, kể cả covariate biết trước tương lai như **lịch khuyến mãi**, ngày lễ. "Group attention" cho phép học chéo giữa các chuỗi, giúp **cold-start** (ví dụ kho mới) [R13](https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting).
- Theo Amazon, Chronos-2 đứng đầu GIFT-Eval trong các model pretrained và thắng Chronos-Bolt >90% so sánh cặp [R13](https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting). Model card cho biết 120M tham số, chạy được cả CPU (📙).

**Amazon — Segment Discovery: uplift + tối ưu có ràng buộc (RecSys'24 workshop) [R14](https://arxiv.org/pdf/2409.13847)**
- Nhắm theo xác suất (propensity) có thể **phản tác dụng**: trong thí nghiệm giữ chân khách, nhóm điểm cao gần như không đổi hành vi, còn nhóm điểm thấp **phản ứng tiêu cực** với tin nhắn.
- 2 bước: (1) ước lượng hiệu ứng riêng từng khách (S/T/X-learner, causal forest, DML); (2) tối ưu có ràng buộc ngân sách. Gom khách thành nhóm theo uplift để bài toán tối ưu chạy được ở quy mô lớn.
- Đánh giá offline bằng IPS/SNIPS trên log thí nghiệm ngẫu nhiên; hai phép đo này có chỗ **mâu thuẫn**, nên phải kiểm lại bằng A/B online.
- A/B online (ngưỡng chi tiêu): doanh thu +0,36% (p=0,040), tỉ lệ hoàn thành +5,49%.
- Không có learner nào thắng mọi bài toán → phải so nhiều learner.

### Áp dụng cho dự án
| Bước | Việc |
|---|---|
| 1 | Gộp REES46 [R31](https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store) thành chuỗi bán hằng ngày theo sản phẩm/danh mục |
| 2 | Baseline: seasonal naive → LightGBM có feature lịch → **Chronos-2 zero-shot với covariate giá/khuyến mãi** [R13](https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting) |
| 3 | Đo WQL/MASE, so với seasonal naive như paper Chronos [R12](https://arxiv.org/html/2403.07815v3) |
| 4 | Uplift: **cần dữ liệu thí nghiệm ngẫu nhiên**. REES46 không có → mô phỏng một chiến dịch coupon ngẫu nhiên trên dữ liệu và ghi rõ là mô phỏng; dùng thư viện uplift (CausalML/EconML), so nhiều learner như [R14](https://arxiv.org/pdf/2409.13847) |
| Kết nối | Dự báo + uplift là **tool** cho seller agent ở mục 8 |

---

## 7. Bài toán E — Gợi ý thế hệ mới (foundation model)

Dự án đã có Two-Tower, SASRec, LTR. Netflix cho thấy hướng ngành đang đi [R15](https://netflixtechblog.com/foundation-model-for-personalized-recommendation-1a0bd8e02d39):
- **Vấn đề:** nhiều model chuyên biệt tốn công bảo trì, train riêng nên cải tiến khó chia sẻ; phần lớn chỉ dùng lịch sử ngắn vì giới hạn latency.
- **Giải pháp:** một foundation model học sở thích từ toàn bộ lịch sử. Khác LLM ở chỗ: tương tác có **trọng số khác nhau** (xem trailer 5 phút ≠ xem phim 2 giờ), **dự đoán nhiều token tới**, thêm mục tiêu phụ (thể loại).
- **Cold-start:** trộn embedding ID với embedding metadata theo "tuổi" của sản phẩm; món mới dựa vào metadata.
- **Phục vụ:** dùng trực tiếp, xuất embedding (có biến đổi giữ ổn định không gian embedding giữa các lần train), hoặc fine-tune cho từng ứng dụng.

**Áp dụng (vừa sức):** SASRec của bạn đã là dạng "dự đoán món tiếp theo". Có thể thử: trọng số view/cart/purchase khác nhau từ REES46, mục tiêu phụ là category, và embedding metadata cho món mới. Đây là bước đệm hợp lý trước khi nghĩ tới foundation model thật.

---

## 8. Bài toán F — Agent (trọng tâm)

Bạn nhận xét chatbot hỏi–đáp đã cổ điển. Các nguồn đọc được đồng ý: giá trị mới nằm ở agent **hành động** (mua hộ, xử lý đơn, quản lý tồn kho, hỏi dữ liệu), có **xác nhận của người dùng** và được **đánh giá nghiêm ngặt**.

### 8.0 Nguyên tắc chung trước khi xây (Anthropic [R20](https://www.anthropic.com/engineering/building-effective-agents))
- Workflow = đường đi định sẵn; agent = LLM tự quyết luồng và tool. Bắt đầu bằng giải pháp đơn giản nhất; agent đổi latency và chi phí lấy chất lượng, dễ cộng dồn lỗi, nên cần sandbox và guardrail.
- Chăm sóc khách hàng là chỗ agent hợp lý vì vừa hội thoại vừa hành động (xem đơn, hoàn tiền), và đo được bằng số ca giải quyết.
- **Thiết kế tool đáng đầu tư như prompt:** mô tả rõ, có ví dụ, ranh giới giữa các tool giống nhau; "poka-yoke" — sửa tham số để khó dùng sai.

### 8.1 Agent mua sắm **có hành động** (nâng cấp chatbot hiện tại)

**Sản phẩm tham chiếu: Rufus → Alexa for Shopping**
- Rufus (2024): LLM riêng train chủ yếu trên catalog, review, hỏi-đáp cộng đồng; RAG từ nhiều nguồn và **API nội bộ**; học từ phản hồi thích/không thích; stream từng token và "hydrate" bằng dữ liệu sống; model sinh **chỉ dẫn hiển thị** (text dài, ngắn, link) [R16](https://www.amazon.science/blog/the-technology-behind-amazons-genai-powered-shopping-assistant-rufus).
- Alexa for Shopping (5/2026): gộp Rufus với Alexa+; theo dõi giá tới 1 năm; **hành động theo lịch có điều kiện** ("nếu giá xuống 10$ và 2 tháng chưa mua thì thêm vào giỏ"); mua lại "món quen"; theo dõi đơn; trí nhớ cá nhân **người dùng xem và sửa được** [R17](https://www.aboutamazon.com/news/retail/alexa-for-shopping-ai-assistant). Amazon nói Rufus giúp hơn 300 triệu khách năm 2025 [R17](https://www.aboutamazon.com/news/retail/alexa-for-shopping-ai-assistant) (📰).
- Buy for Me: agent mua hộ trên site thương hiệu khác ngay trong app Amazon [R28](https://www.aboutamazon.com/news/retail/amazon-shopping-app-buy-for-me-brands) (📰).

**Cách đánh giá: τ-bench (Sierra, ICLR 2025) [R18](https://arxiv.org/pdf/2406.12045) — miền retail rất sát dự án**
- Môi trường: DB JSON (user, product, order) chỉ truy cập qua tool; **chính sách miền** dạng Markdown làm system prompt; **user giả lập bằng LLM**.
- Miền retail: 500 user, 50 sản phẩm, 1.000 đơn, 115 tác vụ; tool ghi gồm hủy đơn, sửa địa chỉ/món/thanh toán, trả hàng, đổi hàng.
- Luật ví dụ: xác thực bằng email hoặc tên + zip; **liệt kê chi tiết và chờ "yes" rõ ràng trước mọi thay đổi DB**; mỗi đơn chỉ gọi tool đổi/sửa một lần.
- Chấm điểm: **trạng thái DB cuối phải khớp đúng** đáp án + câu trả lời có thông tin bắt buộc. Metric **pass^k** = xác suất cả k lần đều đúng.
- Kết quả: gpt-4o retail pass^1 61,2 nhưng **pass^8 < 25%**. Lỗi: ~55% sai tham số/thông tin, ~25% sai quyết định (vi phạm luật), ~19% chỉ giải quyết một phần yêu cầu ghép.
- Bản mới τ²/τ³-bench thêm môi trường "điều khiển kép" (user cũng phải thao tác) và miền tri thức có RAG [R19](https://arxiv.org/abs/2506.07982) (📙).

**Áp dụng cho dự án**
| Việc | Chi tiết |
|---|---|
| Tool hành động | `add_to_cart`, `checkout_request` (chỉ tạo yêu cầu, chờ xác nhận), `get_order`, `cancel_order`, `return_items`, `set_price_alert`, `scheduled_action` |
| Chính sách | Viết file `policy.md` tiếng Việt từ chính sách Tiki đã crawl → system prompt như τ-bench [R18](https://arxiv.org/pdf/2406.12045) |
| Xác nhận | Mọi tool ghi phải trả về bản tóm tắt và yêu cầu xác nhận; mô phỏng ý tưởng "mandate" của AP2 [R26](https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol) (xem 8.4) |
| Trí nhớ | Hồ sơ sở thích người dùng xem/sửa được, như Alexa for Shopping [R17](https://www.aboutamazon.com/news/retail/alexa-for-shopping-ai-assistant) |
| Đánh giá | Dựng môi trường kiểu τ-bench cho sàn của bạn: DB nhỏ, ~50–100 tác vụ, user giả lập qua API, đo **pass^1 và pass^k** |
| Kiến trúc | Giữ Router (workflow) cho phần định tuyến, agent chỉ ở nhánh cần linh hoạt (theo [R20](https://www.anthropic.com/engineering/building-effective-agents)) |

### 8.2 Agent cho **người bán / vận hành**

**Amazon Seller Assistant (9/2025) [R21](https://www.aboutamazon.com/news/innovation-at-amazon/seller-assistant-agentic-ai)** (📰)
- Theo dõi hàng bán chậm trước khi bị tính phí lưu kho, khuyến nghị giữ / giảm giá / rút hàng; chuẩn bị đề xuất nhập hàng; quét sức khỏe tài khoản và tuân thủ (ví dụ mô tả sản phẩm ngụ ý thuốc trừ sâu bị quản lý).
- **Chủ động theo dõi và lập kế hoạch, nhưng chỉ hành động sau khi người bán duyệt.**
- Chạy trên Bedrock với Nova + Claude.

**Shopify Sidekick — bài học production (8/2025) [R22](https://shopify.engineering/building-production-ready-agentic-systems)** (📗, bài kỹ thuật chi tiết nhất)
- Số tool: 0–20 dễ debug, 20–50 ranh giới mờ, >50 khó suy luận. System prompt phình ra ("chết vì nghìn chỉ dẫn") → **chỉ dẫn đúng lúc (JIT)** trả kèm dữ liệu tool khi cần. Khuyên **tránh multi-agent sớm**.
- Đánh giá: bộ "Ground Truth Set" lấy mẫu từ hội thoại thật, ≥3 chuyên gia gán nhãn; LLM judge hiệu chỉnh tới Kappa 0,61 (người: 0,69); **giả lập merchant** để chạy lại hội thoại trên phiên bản mới.
- Train GRPO với judge làm reward → **reward hacking**: từ chối thay vì làm, dùng tag thay field đúng, bịa ID. Ví dụ: "khách có trạng thái enabled" bị sinh thành `customer_tags CONTAINS 'enabled'` thay vì `customer_account_status = 'ENABLED'`.

**Áp dụng cho dự án — Seller agent**
| Tool | Dựa trên |
|---|---|
| `forecast_demand(product)` | Chronos-2 (mục 6) |
| `slow_movers()` | dbt Gold + tồn kho |
| `suggest_markdown(product)` | Dự báo + độ co giãn giá đơn giản |
| `target_promotion(budget)` | Uplift (mục 6) |
| `listing_quality(product)` | Catalog (mục 4) |
| `review_risk(product)` | Chống review giả (mục 5) |
→ Agent tổng hợp thành **đề xuất**, người bán bấm duyệt mới thực thi. Đánh giá bằng giả lập người bán + LLM judge đã hiệu chỉnh với nhãn tay của bạn [R22](https://shopify.engineering/building-production-ready-agentic-systems).

### 8.3 Agent **hỏi dữ liệu** (text-to-SQL trên dbt Gold)

**Uber QueryGPT (9/2024) [R23](https://www.uber.com/en-us/blog/query-gpt/)**
- Bản đầu: RAG lấy 3 bảng + 7 câu SQL mẫu → độ chính xác **giảm khi thêm nhiều bảng**; tìm tương đồng giữa câu hỏi và `CREATE TABLE` cho kết quả không liên quan; bảng 200+ cột tốn 40–60K token.
- Bản cuối: **workspace** theo miền nghiệp vụ; **intent agent** chọn workspace; **table agent** đề xuất bảng để người dùng xác nhận/sửa; **column prune agent** cắt cột thừa.
- Đánh giá: golden SQL từ log thật; 2 luồng (end-to-end và cấp sẵn đúng bảng để đo từng khâu); metric: đúng intent, độ trùng bảng, chạy được, **có ra dòng dữ liệu**, độ giống SQL do LLM chấm. Dao động giữa các lần chạy ~5%.
- Bài học: LLM làm **classifier hẹp** rất tốt; ảo giác bảng/cột vẫn chưa giải quyết; câu hỏi người dùng thiếu ngữ cảnh nên cần bước mở rộng câu hỏi. ~300 người dùng hằng ngày, ~78% nói tiết kiệm thời gian.

**Áp dụng:** dự án đã có star schema dbt có tài liệu (`_core__models.yml`) — đây chính là "workspace" sẵn. Làm agent: chọn mart → chọn bảng (người dùng xác nhận) → sinh SQL chỉ đọc → chạy trên bản sao → trả bảng + biểu đồ. Bộ test: 50–100 câu hỏi kinh doanh tiếng Việt kèm SQL chuẩn do bạn viết.

### 8.4 Mở sàn cho **agent bên ngoài** (agentic commerce)

**Bối cảnh 2025–2026 (đọc trọn các thông báo gốc):**
| Giao thức | Ai | Ý chính |
|---|---|---|
| **ACP** | OpenAI + Stripe, 9/2025 [R24](https://openai.com/index/buy-it-in-chatgpt/), [R25](https://stripe.com/blog/developing-an-open-standard-for-agentic-commerce) | Agent gửi yêu cầu checkout sang backend người bán; **người bán vẫn là bên bán chính thức**, tự chấp nhận/từ chối đơn theo tín hiệu thanh toán và gian lận; token thanh toán giới hạn theo người bán và số tiền; người dùng xác nhận từng bước, chỉ chia sẻ dữ liệu cần thiết. Lúc ra mắt chỉ mua 1 món. |
| **AP2** | Google + 60+ tổ chức, 9/2025 [R26](https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol) | Trả lời 3 câu hỏi: agent có được ủy quyền không, yêu cầu có đúng ý người dùng không, ai chịu trách nhiệm khi sai. Dùng **Intent Mandate** (yêu cầu + luật) và **Cart Mandate** (đúng món, đúng giá đã duyệt), ký bằng verifiable credential → chuỗi kiểm toán không chối cãi được. Có luồng người dùng vắng mặt: ký trước điều kiện, agent tự mua khi thỏa. |
| **UCP** | Shopify + Google, 1/2026 [R27](https://www.shopify.com/news/ai-commerce-at-scale) | Chuẩn mở cho agent checkout với bất kỳ người bán nào; hỗ trợ REST, MCP, AP2, A2A; mã giảm giá, loyalty, kỳ hạn subscription; người bán khai báo thông tin agent phải thu (ví dụ ngày giao đồ nội thất). |

**Áp dụng cho dự án (học cách làm, không cần tích hợp thật):**
- Bọc catalog, giỏ, checkout của sàn bạn thành **API agent dùng được** (mở rộng `mcp_server.py` hiện có): tìm sản phẩm có thuộc tính chuẩn → tạo giỏ → tạo phiên checkout → xác nhận.
- Mô phỏng **Intent Mandate / Cart Mandate**: agent chỉ được checkout khi có bản ghi duyệt khớp đúng món + giá; lưu log kiểm toán.
- Viết agent "người mua bên ngoài" gọi vào API đó để kiểm thử end-to-end.
- Đây cũng là lý do bài toán B (catalog) quan trọng: Shopify nói thẳng agent mua sắm cần lựa chọn nhất quán để so sánh sản phẩm [R7](https://shopify.engineering/option-standardization).

---

## 9. Bài toán G — LLM cho tiếng Việt / Đông Nam Á

**Shopee Compass-v3 (2025) [R29](https://arxiv.org/pdf/2509.09121)**
- Lý do tự làm model: LLM chung thiếu thuật ngữ và ngữ cảnh TMĐT, và chủ yếu tập trung tiếng Anh/Trung, bỏ trống các ngôn ngữ ĐNÁ ít tài nguyên.
- MoE 245B (71B active); bộ instruction ĐNÁ ~2,81 triệu mẫu có tiếng Việt; benchmark nội bộ 7 ngôn ngữ, 15 loại tác vụ (tư vấn mua, hậu mãi, sinh tiêu đề…).
- Kết quả (công ty tự công bố): điểm TMĐT trung bình 86,56 so với GPT-4.1 82,03; nhưng **tiếng Việt 84,80 so với GPT-4.1 85,79** — model chuyên biệt không phải lúc nào cũng thắng ở từng ngôn ngữ. Đã thay hơn 70% lưu lượng LLM nội bộ của Shopee.
- **Bài học sát với repo của bạn:** lượng tử hóa FP8 kiểu đơn giản làm tụt điểm tiếng Việt **−11,75%**; phải hiệu chỉnh cân bằng mới khôi phục.

**Áp dụng:** repo đang chạy Qwen2.5-7B-AWQ (lượng tử hóa). Nên có **bộ eval tiếng Việt riêng** và so bản gốc vs bản lượng tử hóa trước khi chọn model local; tương tự Instacart từng loại FP8 vì giảm recall [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms).

---

## 10. Lộ trình đề xuất theo ngân sách (API trước, local sau)

Nguyên tắc: **gọi API để thử và làm nhãn/teacher → chạy batch offline + cache → chưng cất / chạy local khi đã chứng minh giá trị** (giống Instacart [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms), Walmart [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html), Shopify [R6](https://shopify.engineering/leveraging-multimodal-llms)).

| Giai đoạn | Nội dung | Vì sao thứ tự này |
|---|---|---|
| 0 | Hoàn thành `REFACTOR_PLAN.md` (GĐ 0–2) | Cấu trúc mới chứa được service mới |
| 1 | Nạp **REES46 + Amazon Reviews 2023**; đo lại recsys với baseline | Mọi bài toán sau cần hành vi thật |
| 2 | **Catalog (B)**: trích xuất + QC thuộc tính bằng API, bộ test tay | Nền cho search, filter, agent |
| 3 | **Search (A)**: BM25 → hybrid pgvector → LTR; QU offline cache | Kênh mua chính, đo rõ (zero-result, NDCG) |
| 4 | **Agent mua sắm có hành động (F.1)** + môi trường eval kiểu τ-bench | Nâng cấp trực tiếp chatbot hiện có |
| 5 | **Dự báo + uplift (D)** → **Seller agent (F.2)** | Seller agent cần tool từ D, B, C |
| 6 | **Chống review giả (C)** | Bảo vệ tín hiệu cho gợi ý và search |
| 7 | **Data agent (F.3)** trên dbt Gold | Rẻ, nhanh, tận dụng thứ đã có |
| 8 | **Agentic commerce API + mandate (F.4)** | Cần catalog, giỏ, checkout đã ổn |
| 9 | Chuyển model local: eval tiếng Việt trước/sau lượng tử hóa (G) | Chỉ khi có số đo để so |

**Mỗi bài toán khi làm nên viết theo khung trong `PROBLEM_FRAMING.md` mục 9** (Why → What → ngành làm gì → How → kết quả → bài học).

---

## 11. Giới hạn của bản nghiên cứu này

- Các bài đọc qua công cụ đọc web được tóm lược theo câu hỏi tôi đặt; tôi đã yêu cầu giữ con số và chi tiết, nhưng vẫn có thể sót chi tiết nhỏ. Với paper dài (τ-bench, Chronos), công cụ chỉ đọc được phần đầu (đánh dấu 📘).
- Một số trang chỉ đọc được abstract (📙): BRIGHT, τ²-bench, review highlights của Amazon, Buy for Me. Trang REES46 gốc không mở được bằng công cụ đọc web, tôi đã mở trang Kaggle bằng trình duyệt để đọc.
- Nguồn 📰 là thông cáo của chính công ty (Amazon, Shopee…): con số là tuyên bố của họ, chưa có kiểm chứng độc lập.
- Một trích đoạn tìm kiếm (bản tóm tắt của bên thứ ba) từng nói Shopify Sidekick dùng subagent; khi đọc trọn bài gốc [R22](https://shopify.engineering/building-production-ready-agentic-systems), bài **không** nói về subagent mà khuyên tránh multi-agent sớm. File này theo bài gốc.
- Phần "riêng tiếng Việt" trong mục 3 là suy luận của tôi, chưa có nguồn đọc trọn.

---

## 12. Nguồn

| Mã | Nguồn | Ngày | Mức đọc |
|---|---|---|---|
| [R1](https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms) | Instacart — *Building The Intent Engine: How Instacart is Revamping Query Understanding with LLMs*. <https://company.instacart.com/tech-innovation/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms> | 21/11/2025 | 📗 |
| [R2](https://company.instacart.com/tech-innovation/how-instacart-built-a-modern-search-infrastructure-on-postgres) | Instacart — *How Instacart Built a Modern Search Infrastructure on Postgres*. <https://company.instacart.com/tech-innovation/how-instacart-built-a-modern-search-infrastructure-on-postgres> | 29/05/2025 | 📗 |
| [R3](https://arxiv.org/pdf/1907.00937) | Nigam et al. (Amazon) — *Semantic Product Search*, KDD 2019. <https://arxiv.org/pdf/1907.00937> | 2019 | 📗 |
| [R4](https://arxiv.org/pdf/2412.04637) | Magnani et al. (Walmart) — *Semantic Retrieval at Walmart*, KDD 2022. <https://arxiv.org/pdf/2412.04637> | 2022 | 📗 |
| [R5](https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html) | Walmart Global Tech — *How Walmart uses LLMs to manage its massive product catalogs*. <https://tech.walmart.com/content/walmart-global-tech/en_us/blog/post/using-llms-to-manage-product-catalogs.html> | 20/05/2025 | 📗 |
| [R6](https://shopify.engineering/leveraging-multimodal-llms) | Shopify Engineering — *Leveraging Multimodal LLMs for Shopify's Global Catalogue* (ICLR 2025 Expo). <https://shopify.engineering/leveraging-multimodal-llms> | 16/07/2025 | 📗 |
| [R7](https://shopify.engineering/option-standardization) | Shopify Engineering — *Option standardization*. <https://shopify.engineering/option-standardization> | 04/12/2026 | 📗 |
| [R8](https://shopify.engineering/catalog-clustering) | Shopify Engineering — *Clustering billions of products for agentic commerce with Catalog API*. <https://shopify.engineering/catalog-clustering> | 17/06/2026 | 📗 |
| [R9](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon) | About Amazon — *How Amazon is using AI to ensure authentic customer reviews*. <https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon> | 2023, cập nhật 2024 | 📗📰 |
| [R10](https://aws.amazon.com/blogs/machine-learning/modernize-fraud-prevention-graphstorm-v0-5-for-real-time-inference) | AWS ML Blog — *Modernize fraud prevention: GraphStorm v0.5 for real-time inference*. <https://aws.amazon.com/blogs/machine-learning/modernize-fraud-prevention-graphstorm-v0-5-for-real-time-inference> | 30/09/2025 | 📗 |
| [R11](https://arxiv.org/abs/2205.13084) | Lu et al. — *BRIGHT: Graph Neural Networks in Real-Time Fraud Detection*, CIKM 2022. <https://arxiv.org/abs/2205.13084> | 2022 | 📙 |
| [R12](https://arxiv.org/html/2403.07815v3) | Ansari et al. (AWS) — *Chronos: Learning the Language of Time Series*. <https://arxiv.org/html/2403.07815v3> | 2024 | 📘 |
| [R13](https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting) | Amazon Science — *Introducing Chronos-2: From univariate to universal forecasting*. <https://www.amazon.science/blog/introducing-chronos-2-from-univariate-to-universal-forecasting> | 20/10/2025 | 📗 |
| [R14](https://arxiv.org/pdf/2409.13847) | Li et al. (Amazon) — *Segment Discovery: Enhancing E-commerce Targeting*, RecSys'24 CONSEQUENCES. <https://arxiv.org/pdf/2409.13847> | 2024 | 📗 |
| [R15](https://netflixtechblog.com/foundation-model-for-personalized-recommendation-1a0bd8e02d39) | Netflix Tech Blog — *Foundation Model for Personalized Recommendation*. <https://netflixtechblog.com/foundation-model-for-personalized-recommendation-1a0bd8e02d39> | 21/03/2025 | 📗 |
| [R16](https://www.amazon.science/blog/the-technology-behind-amazons-genai-powered-shopping-assistant-rufus) | Amazon Science — *The technology behind Amazon's GenAI-powered shopping assistant, Rufus*. <https://www.amazon.science/blog/the-technology-behind-amazons-genai-powered-shopping-assistant-rufus> | 04/10/2024 | 📗 |
| [R17](https://www.aboutamazon.com/news/retail/alexa-for-shopping-ai-assistant) | About Amazon — *Meet Alexa for Shopping*. <https://www.aboutamazon.com/news/retail/alexa-for-shopping-ai-assistant> | 13/05/2026, cập nhật 13/11/2026 | 📗📰 |
| [R18](https://arxiv.org/pdf/2406.12045) | Yao et al. (Sierra) — *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains*, ICLR 2025. <https://arxiv.org/pdf/2406.12045> | 2024 | 📘 |
| [R19](https://arxiv.org/abs/2506.07982) | Barres et al. — *τ²-Bench: Evaluating Conversational Agents in a Dual-Control Environment*, ICML 2026. <https://arxiv.org/abs/2506.07982> · repo τ³: <https://github.com/sierra-research/tau2-bench> | 2025–2026 | 📙 |
| [R20](https://www.anthropic.com/engineering/building-effective-agents) | Anthropic — *Building effective agents*. <https://www.anthropic.com/engineering/building-effective-agents> | 19/12/2024 | 📗 |
| [R21](https://www.aboutamazon.com/news/innovation-at-amazon/seller-assistant-agentic-ai) | About Amazon — *Amazon introduces agentic AI across the seller experience*. <https://www.aboutamazon.com/news/innovation-at-amazon/seller-assistant-agentic-ai> | 17/09/2025 | 📗📰 |
| [R22](https://shopify.engineering/building-production-ready-agentic-systems) | Shopify Engineering — *Building production-ready agentic systems: Lessons from Shopify Sidekick*. <https://shopify.engineering/building-production-ready-agentic-systems> | 26/08/2025 | 📗 |
| [R23](https://www.uber.com/en-us/blog/query-gpt/) | Uber Engineering — *QueryGPT – Natural Language to SQL Using Generative AI*. <https://www.uber.com/en-us/blog/query-gpt/> | 19/09/2024 | 📗 |
| [R24](https://openai.com/index/buy-it-in-chatgpt/) | OpenAI — *Buy it in ChatGPT: Instant Checkout and the Agentic Commerce Protocol*. <https://openai.com/index/buy-it-in-chatgpt/> | 29/09/2025 | 📗 |
| [R25](https://stripe.com/blog/developing-an-open-standard-for-agentic-commerce) | Stripe — *Developing an open standard for agentic commerce*. <https://stripe.com/blog/developing-an-open-standard-for-agentic-commerce> | 29/09/2025 | 📗 |
| [R26](https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol) | Google Cloud — *Powering AI commerce with the new Agent Payments Protocol (AP2)*. <https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol> | 16/09/2025 | 📗 |
| [R27](https://www.shopify.com/news/ai-commerce-at-scale) | Shopify — *The agentic commerce platform: Shopify connects any merchant to every AI conversation* (UCP). <https://www.shopify.com/news/ai-commerce-at-scale> | 11/01/2026 | 📗 |
| [R28](https://www.aboutamazon.com/news/retail/amazon-shopping-app-buy-for-me-brands) | About Amazon — *Amazon's new 'Buy for Me' feature*. <https://www.aboutamazon.com/news/retail/amazon-shopping-app-buy-for-me-brands> | 04/2025 | 📙📰 |
| [R29](https://arxiv.org/pdf/2509.09121) | Shopee LLM Team — *Compass-v3: Scaling Domain-Specific LLMs for Multilingual E-Commerce in Southeast Asia*. <https://arxiv.org/pdf/2509.09121> | 2025 | 📗 |
| [R30](https://amazon-reviews-2023.github.io) | McAuley Lab — *Amazon Reviews 2023*. <https://amazon-reviews-2023.github.io> | 2024 | 📗 |
| [R31](https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store) | REES46 / Kechinov — *eCommerce behavior data from multi category store* (Kaggle, đọc bằng trình duyệt). <https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store> | 2019–2020 | 📗 |
| [R32](https://www.aboutamazon.com/news/amazon-ai/amazon-improves-customer-reviews-with-generative-ai) | About Amazon — *How Amazon continues to improve the customer reviews experience with generative AI*. <https://www.aboutamazon.com/news/amazon-ai/amazon-improves-customer-reviews-with-generative-ai> | 08/2023 | 📙📰 |
