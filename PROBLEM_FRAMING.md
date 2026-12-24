# Định khung dự án: Bài toán sản phẩm → Kỹ thuật áp dụng

> Ngày lập: 12/12/2026 · Bản nháp
> Mục đích: sắp xếp lại cách **trình bày và thiết kế** dự án theo hướng *bài toán sản phẩm trước, kỹ thuật sau*, đối chiếu với tài liệu của các nguồn uy tín (AWS, Google, NVIDIA, Anthropic, các paper RecSys/NLP).
> Đi kèm: `REFACTOR_PLAN.md` (tái cấu trúc code). File này là nền để viết lại README ở Giai đoạn 5.
> Danh sách nguồn đầy đủ ở [cuối file](#nguồn-tham-khảo). Ký hiệu `[S1](https://docs.aws.amazon.com/wellarchitected/latest/machine-learning-lens/ml-lifecycle-phase-business-goal.html)`, `[S2](https://developers.google.com/machine-learning/guides/rules-of-ml)`… trỏ tới mục tương ứng.

---

## Mục lục
1. [Nguyên tắc: vì sao phải bắt đầu từ bài toán](#1-nguyên-tắc-vì-sao-phải-bắt-đầu-từ-bài-toán)
2. [Bức tranh tổng: 6 bài toán của nền tảng](#2-bức-tranh-tổng-6-bài-toán-của-nền-tảng)
3. [Bài toán 1 — Gợi ý sản phẩm cá nhân hóa](#bài-toán-1--gợi-ý-sản-phẩm-cá-nhân-hóa)
4. [Bài toán 2 — Phản hồi của khách phải tác động ngay](#bài-toán-2--phản-hồi-của-khách-phải-tác-động-ngay)
5. [Bài toán 3 — Trợ lý mua sắm trả lời đúng, không bịa](#bài-toán-3--trợ-lý-mua-sắm-trả-lời-đúng-không-bịa)
6. [Bài toán 4 — Vận hành LLM với chi phí, độ trễ và an toàn chấp nhận được](#bài-toán-4--vận-hành-llm-với-chi-phí-độ-trễ-và-an-toàn-chấp-nhận-được)
7. [Bài toán 5 — Dữ liệu đáng tin cho cả ML và phân tích](#bài-toán-5--dữ-liệu-đáng-tin-cho-cả-ml-và-phân-tích)
8. [Bài toán 6 — Model không âm thầm xuống cấp, triển khai an toàn](#bài-toán-6--model-không-âm-thầm-xuống-cấp-triển-khai-an-toàn)
9. [Khung tài liệu cho mỗi bài toán (design doc rút gọn)](#9-khung-tài-liệu-cho-mỗi-bài-toán-design-doc-rút-gọn)
10. [Bố cục README mới](#10-bố-cục-readme-mới)
11. [Checklist việc cần làm](#11-checklist-việc-cần-làm)
12. [Nguồn tham khảo](#nguồn-tham-khảo)

---

## 1. Nguyên tắc: vì sao phải bắt đầu từ bài toán

| Nguyên tắc | Nguồn | Áp dụng cho dự án |
|---|---|---|
| Xác định mục tiêu kinh doanh là giai đoạn **quan trọng nhất** của vòng đời ML; sau đó mới “định khung” thành bài toán ML và chọn cách đo giá trị bằng business metric. | AWS Well-Architected ML Lens [S1](https://docs.aws.amazon.com/wellarchitected/latest/machine-learning-lens/ml-lifecycle-phase-business-goal.html) | Mỗi bài toán trong README phải mở đầu bằng *ai đau, đau gì, đo bằng gì* — không mở đầu bằng tên công nghệ. |
| Có thể ra mắt sản phẩm **chưa cần ML**; thiết kế và cài đặt **metric trước**. | Google — Rules of ML [S2](https://developers.google.com/machine-learning/guides/rules-of-ml), Eugene Yan [S3](https://eugeneyan.com/writing/first-rule-of-ml/) | Mỗi bài toán cần một **baseline không-ML / heuristic** (ví dụ: gợi ý theo độ phổ biến) và metric đo được trước khi khoe model. |
| Tìm giải pháp **đơn giản nhất**, chỉ tăng độ phức tạp khi cần. | Anthropic — Building effective agents [S4](https://www.anthropic.com/engineering/building-effective-agents) | Với từng kỹ thuật, phải trả lời được: “cách đơn giản hơn là gì, vì sao chưa đủ?”. |
| Design doc nên đi theo **Why → What → How**: vì sao giải bài toán này, giải cái gì, rồi mới đến cách làm. | Eugene Yan — ML design docs [S5](https://eugeneyan.com/writing/ml-design-docs/) | Dùng làm khung cho từng mục bài toán (xem mục 9). |
| Một hệ thống ML thật chỉ có **phần nhỏ là code ML**; phần lớn là cấu hình, thu thập/kiểm định dữ liệu, serving, monitoring… | Google Cloud MLOps [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning) (dựa trên paper *Hidden Technical Debt in ML Systems*) | Giải thích vì sao dự án có Kafka, dbt, Prometheus… — mỗi thứ phải gắn vào một bài toán, không đứng riêng. |

**Hệ quả:** README hiện tại chia theo **tầng công nghệ** (Data Pipeline → Training → Deploy → Terraform → CI/CD → Observability). Nên đổi sang chia theo **bài toán sản phẩm**. Công nghệ chỉ xuất hiện như *câu trả lời* cho một bài toán.

---

## 2. Bức tranh tổng: 6 bài toán của nền tảng

Bối cảnh sản phẩm: **sàn TMĐT tiếng Việt (dữ liệu Tiki)**. Có 3 nhóm người dùng: **khách mua**, **đội vận hành/CSKH**, **đội dữ liệu/kinh doanh**.

| # | Bài toán sản phẩm | Người hưởng lợi | Sản phẩm tương tự trong ngành | Kỹ thuật chính trong repo |
|---|---|---|---|---|
| 1 | Khách tìm được sản phẩm phù hợp nhanh hơn, kể cả khách mới | Khách mua | Amazon Personalize [S7](https://docs.aws.amazon.com/personalize/latest/dg/filter.html), NVIDIA Merlin [S8](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin) | Two-Tower + FAISS/Qdrant, SASRec, LightGCN, ensemble rerank, cross-sell (lift) |
| 2 | Hành vi/đánh giá mới phải ảnh hưởng gợi ý trong vài giây | Khách mua | Amazon Personalize real-time events [S9](https://docs.aws.amazon.com/personalize/latest/dg/recording-events.html) | Kafka, PhoBERT sentiment, Feast online (Redis), cache invalidation |
| 3 | Trả lời câu hỏi mua sắm và chính sách, đúng sự thật | Khách mua, CSKH | Amazon Rufus [S10](https://spectrum.ieee.org/amazon-rufus), [S11](https://www.aboutamazon.com/news/retail/amazon-rufus) | LangGraph (routing workflow), RAG + cross-encoder, tools gọi recsys |
| 4 | Chạy LLM trong ngân sách và an toàn | Vận hành | — (nguyên tắc từ [S4](https://www.anthropic.com/engineering/building-effective-agents)) | vLLM + AWQ trên GPU spot, semantic cache, cost guard, guardrails, PII redaction |
| 5 | Dữ liệu sạch, có lịch sử, dùng chung cho ML & phân tích | Data/Business | Google MLOps — data verification [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning) | Spark + Iceberg, Great Expectations, dbt star schema, SCD2, RFM, A/B significance |
| 6 | Phát hiện model xuống cấp, triển khai lặp lại an toàn | ML/Vận hành | Google MLOps levels [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning), ML Test Score [S12](https://research.google/pubs/pub46555/) | Evidently drift → retrain DAG, MLflow, Prometheus/Grafana/Jaeger, CI/CD OIDC, Terraform |

**Ánh xạ sang cấu trúc thư mục mới (REFACTOR_PLAN):**
BT1 → `services/recsys_api` + `ml/recsys` · BT2 → `services/stream_*` + `ml/nlp` + `ml/feature_store` · BT3–4 → `services/agent_api` + `ml/agent_eval` · BT5 → `pipelines/` · BT6 → `monitoring/` + `deploy/` + `.github/`

---

## Bài toán 1 — Gợi ý sản phẩm cá nhân hóa

### Why — Vấn đề sản phẩm
- Catalog lớn, khách không thể duyệt hết → bỏ đi khi không thấy món phù hợp.
- Khách mới / không đăng nhập không có lịch sử (**cold-start**).
- Gợi ý chỉ theo độ phổ biến thì giống nhau cho mọi người.

### What — Định nghĩa thành công
| Loại | Metric | Ghi chú |
|---|---|---|
| Business (online, mô phỏng) | CTR, add-to-cart rate, doanh thu/phiên | Job `experiment_results.py` ghi `gold.experiment_results` → điền số từ đây |
| Offline | Recall@K, NDCG@K, HitRate@K, coverage, diversity | **Phải so với baseline** (mục dưới) |
| Hệ thống | p95 latency `/recommend`, throughput | Có sẵn báo cáo loadtest |

### Ngành làm thế nào
- **Phễu nhiều tầng.** Hệ thống gợi ý và tìm kiếm trong công nghiệp thường chia theo 2 trục: offline vs online, và *retrieval* (nhanh, thô) vs *ranking* (chậm, chính xác) [S13](https://eugeneyan.com/writing/system-design-for-discovery/). NVIDIA mở rộng thành **4 tầng: Retrieval → Filtering → Scoring → Ordering**. Tầng Filtering dùng để loại các món mà model khó tự học được luật nghiệp vụ, ví dụ món đã mua hoặc món không được bán [S8](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin), [S14](https://medium.com/nvidia-merlin/recommender-systems-not-just-recommender-models-485c161c755e).
- **Two-Tower với in-batch negatives bị lệch về món phổ biến.** Món phổ biến hay xuất hiện trong batch nên bị phạt quá mức khi làm negative. Google đề xuất hiệu chỉnh xác suất lấy mẫu (logQ correction) và đã dùng cho retrieval của YouTube [S15](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/).
- **Cẩn thận “tiến bộ ảo”.** Một nghiên cứu đạt giải best paper RecSys 2019 thử tái lập 18 thuật toán neural gợi ý. Chỉ 7 thuật toán tái lập được, và 6 trong số đó thường thua các phương pháp đơn giản như nearest-neighbor [S16](https://arxiv.org/abs/1907.06902). → Bắt buộc có baseline mạnh.
- **Sản phẩm tham chiếu — Amazon Personalize:** có filter để loại món theo luật, có “exploration” cho món mới, cập nhật theo sự kiện real-time [S7](https://docs.aws.amazon.com/personalize/latest/dg/filter.html), [S9](https://docs.aws.amazon.com/personalize/latest/dg/recording-events.html). Dùng làm thước đo “tính năng tối thiểu” cho một hệ gợi ý.

### How — Kỹ thuật trong repo, ánh xạ vào phễu 4 tầng
| Tầng [S8](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin) | Trong repo | Nhận xét / việc cần làm |
|---|---|---|
| Retrieval | Two-Tower (InfoNCE + in-batch negatives) + FAISS/Qdrant; LightGCN; SASRec cho session | ✅ Đúng pattern. ☐ Kiểm tra đã có **logQ correction** chưa [S15](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/); nếu chưa, đây là cải tiến có paper gốc để trích. |
| Filtering | Đang **trộn trong trọng số** (sentiment tiêu cực làm giảm điểm) | ☐ Tách thành tầng filter tường minh: loại món đã mua, hết hàng, món khách vừa chê → dễ giải thích và dễ test hơn [S14](https://medium.com/nvidia-merlin/recommender-systems-not-just-recommender-models-485c161c755e). |
| Scoring | Ensemble có trọng số (thay XGBoost LTR vì LTR phụ thuộc gần hết vào `category_match`) | ✅ Quyết định tốt, nên viết thành ADR. ☐ Ghi rõ cách chọn trọng số (tune offline? Optuna?). |
| Ordering | Cross-sell theo lift, giá gần | ☐ Thêm đa dạng hóa (không 5 món cùng category) nếu chưa có. |

### Baseline bắt buộc (theo [S2](https://developers.google.com/machine-learning/guides/rules-of-ml), [S16](https://arxiv.org/abs/1907.06902))
1. Popularity toàn cục / theo category
2. ItemKNN (co-occurrence)
3. Two-Tower đơn lẻ
4. Ensemble đầy đủ

→ Trình bày trong **một bảng NDCG@10 / Recall@50**. Không có bảng này thì người đọc không biết model phức tạp có đáng hay không.

---

## Bài toán 2 — Phản hồi của khách phải tác động ngay

### Why
Khách vừa để lại đánh giá 1 sao cho một sản phẩm. Nếu sản phẩm đó (hoặc món tương tự) vẫn xuất hiện trong gợi ý tới hôm sau (do batch chạy hằng ngày), trải nghiệm rất tệ.

### What
| Metric | Mục tiêu (điền) |
|---|---|
| Thời gian từ lúc gửi review → gợi ý thay đổi (freshness) | ≤ __ giây (p95) |
| Độ chính xác sentiment tiếng Việt (F1 macro) | __ |
| Tỉ lệ message vào DLQ | < __ % |

### Ngành làm thế nào
- Amazon Personalize: với sự kiện ghi qua API real-time, model và filter **dùng dữ liệu mới trong vài giây**. Còn dữ liệu nạp hàng loạt thì filter có thể mất tới khoảng 20 phút mới cập nhật [S9](https://docs.aws.amazon.com/personalize/latest/dg/recording-events.html), [S7](https://docs.aws.amazon.com/personalize/latest/dg/filter.html). → Đây chính là trade-off **stream vs batch** mà repo đang giải. Có thể trích để biện minh vì sao cần Kafka.
- NVIDIA Merlin mô tả việc đưa feature từ offline sang online store (Redis) cho gợi ý real-time [S17](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin). Pattern này giống Feast + Redis trong repo.

### How — trong repo
`POST /reviews` → Kafka `new_reviews` → consumer: PhoBERT (ONNX) → ghi Feast online + Iceberg → xóa cache gợi ý của khách. Lỗi thì vào `new_reviews_dlq`.

| Câu hỏi “vì sao” | Câu trả lời nên viết |
|---|---|
| Vì sao Kafka mà không gọi thẳng API? | Tách producer/consumer, chịu tải đột biến, có DLQ, replay được |
| Vì sao PhoBERT? | Model pre-train cho tiếng Việt; so sánh với baseline (từ điển cảm xúc / model đa ngôn ngữ) bằng F1 |
| Vì sao Feast? | Cùng định nghĩa feature cho training (offline) và serving (online) → giảm training/serving skew (Rules of ML #37 [S2](https://developers.google.com/machine-learning/guides/rules-of-ml)) |

---

## Bài toán 3 — Trợ lý mua sắm trả lời đúng, không bịa

### Why
- Khách hỏi chính sách (đổi trả, bảo hành, vận chuyển) và hỏi sản phẩm bằng tiếng Việt tự nhiên, viết sai chính tả (“tôi mún hoàn trả”).
- CSKH tốn người cho câu hỏi lặp lại.
- Rủi ro lớn nhất: **trả lời sai chính sách** (bịa).

### What
| Loại | Metric |
|---|---|
| Chất lượng RAG | Faithfulness, Answer relevance, Context precision/recall (RAGAS) [S18](https://arxiv.org/abs/2309.15217) |
| Hành vi agent | Tỉ lệ chọn đúng route/tool, tỉ lệ gọi tool lỗi |
| Sản phẩm | Tỉ lệ 👍/👎 (topic `agent_feedback`), tỉ lệ chuyển sang người thật |
| Hệ thống | Time-to-first-token, chi phí/hội thoại |

### Ngành làm thế nào
- **Amazon Rufus**: trợ lý mua sắm dùng RAG trên nhiều nguồn: catalog, review khách, hỏi-đáp cộng đồng [S10](https://spectrum.ieee.org/amazon-rufus). Khách có thể đánh giá câu trả lời bằng 👍/👎 và góp ý tự do [S11](https://www.aboutamazon.com/news/retail/amazon-rufus). → Repo có cấu trúc rất giống (catalog + KB chính sách + topic feedback). Nên nêu so sánh này ngay trong README.
- **Workflow vs Agent (Anthropic)**: *workflow* là LLM và tool chạy theo đường code định sẵn; *agent* là LLM tự quyết luồng và tool [S4](https://www.anthropic.com/engineering/building-effective-agents). Mẫu **Routing**: phân loại đầu vào rồi chuyển sang bước chuyên biệt. Mẫu này hợp với tác vụ có các nhóm câu hỏi tách bạch [S4](https://www.anthropic.com/engineering/building-effective-agents).
  → Router của repo (câu hỏi chính sách → `kb_search` cố định; câu hỏi sản phẩm → LLM chọn tool) **chính là routing workflow + agent con**. Nên gọi đúng tên và trích [S4](https://www.anthropic.com/engineering/building-effective-agents). Lý do đã có trong code (model nhỏ gọi tool không ổn định) là một quyết định thiết kế rất đáng viết thành ADR.
- **Đánh giá RAG**: RAGAS định nghĩa *faithfulness* là câu trả lời phải suy ra được từ context, và *answer relevance* là trả lời đúng câu hỏi; không cần nhãn ground-truth [S18](https://arxiv.org/abs/2309.15217).

### How — trong repo
LangGraph `StateGraph` tự viết: Router → (`kb_search` | LLM + 4 tools) → generate (stream). RAG: chunk theo câu ~600 ký tự → embedding tiếng Việt → FAISS → cross-encoder đa ngôn ngữ → LLM.

☐ Việc cần làm: công bố bảng RAGAS/DeepEval **trước/sau** các quyết định chính (bật reranker, ép route chính sách, đổi reranker sang đa ngôn ngữ).

---

## Bài toán 4 — Vận hành LLM với chi phí, độ trễ và an toàn chấp nhận được

### Why
LLM là thành phần đắt và chậm nhất. Một chatbot công khai còn bị prompt injection, lạm dụng, lộ dữ liệu cá nhân.

### What
Chi phí/1000 hội thoại, p95 time-to-first-token, cache hit rate, số request bị guardrail chặn (đúng/sai), số lần chạm ngưỡng ngân sách.

### Ngành làm thế nào
- Anthropic lưu ý: hệ thống agentic thường **đổi độ trễ và chi phí lấy chất lượng**, nên chỉ dùng khi đáng. Với nhiều ứng dụng, tối ưu một lần gọi LLM với retrieval là đủ [S4](https://www.anthropic.com/engineering/building-effective-agents). → Lý do cho semantic cache, cho router “đi tắt” không qua vòng tool, và cho cost guard.

### How — trong repo
vLLM (PagedAttention, continuous batching) + Qwen2.5-7B AWQ trên GPU spot; semantic cache (Redis); `cost_guard.py` (ngân sách + circuit breaker); `guardrails.py`, `policy_engine.py`, `security.py` (PII redaction, rate limit, chặn injection).

☐ Việc cần làm: bảng so sánh **chi phí và độ trễ** giữa (a) API thương mại, (b) Ollama CPU, (c) vLLM GPU spot. Đây là lập luận “vì sao tự host” mà người đọc sẽ hỏi.

---

## Bài toán 5 — Dữ liệu đáng tin cho cả ML và phân tích

### Why
Dữ liệu crawl bẩn (trùng, thiếu, sai định dạng). Đội kinh doanh cần số liệu ổn định (sức khỏe thương hiệu, phân khúc RFM, kết quả A/B), còn ML cần dữ liệu huấn luyện tái lập được.

### What
Tỉ lệ bản ghi qua quality gate, độ trễ dữ liệu (data freshness), số test dbt pass, khả năng truy lại phiên bản dữ liệu đã train model (time travel).

### Ngành làm thế nào
- Google liệt kê **thu thập dữ liệu** và **kiểm định dữ liệu (data verification)** là thành phần bắt buộc của hệ thống ML, bên cạnh code model [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning).
- Rules of ML: cẩn thận khi join bảng lúc train và lúc serve vì dữ liệu bảng có thể đã đổi; cần đo training/serving skew [S2](https://developers.google.com/machine-learning/guides/rules-of-ml). → Lý do cho Iceberg (time travel) và SCD Type 2 snapshot.

### How — trong repo
Bronze → Silver (Spark, dedup, Great Expectations) → Iceberg → Gold (dbt star schema, SCD2 snapshots, RFM, brand health, A/B). Airflow điều phối hằng ngày.

---

## Bài toán 6 — Model không âm thầm xuống cấp, triển khai an toàn

### Why
Hành vi mua sắm thay đổi (mùa vụ, khuyến mãi). Model đúng hôm nay có thể sai tháng sau mà không ai biết. Mỗi lần deploy tay đều dễ hỏng.

### Ngành làm thế nào
- **Thang trưởng thành MLOps của Google** [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning):
  - Level 0: mọi bước thủ công.
  - Level 1: tự động hóa pipeline ML để huấn luyện liên tục.
  - Level 2: CI/CD tự động cho cả pipeline.
  → Nên **tự đánh giá trung thực** repo đang ở level nào cho từng phần. Ví dụ: retrain DAG khi drift ≈ level 1; CI/CD hiện mới cho image service, chưa cho pipeline training.
- **ML Test Score (Google)**: 28 bài test và nhu cầu monitoring cụ thể để đo mức sẵn sàng production và giảm nợ kỹ thuật [S12](https://research.google/pubs/pub46555/). → Có thể **tự chấm điểm repo** theo rubric này và đưa bảng điểm vào README/docs. Đây là bằng chứng mạnh hơn nhiều so với liệt kê công cụ.
- **Model Card** [S19](https://arxiv.org/abs/1810.03993): tài liệu ngắn đi kèm model, gồm chi tiết model, mục đích sử dụng, metric, dữ liệu train/eval, phân tích định lượng, lưu ý và giới hạn [S20](https://arxiv.org/pdf/2307.11525). → Repo đã có `training/model_card.py`. Nên xuất model card cho Two-Tower, SASRec, PhoBERT vào `docs/model_cards/`.

### How — trong repo
Evidently drift → Airflow `retrain.py` có điều kiện; MLflow registry; `prompt_eval_gate.py` (chặn prompt mới nếu eval tụt); Prometheus/Grafana/Jaeger/DCGM; GitHub Actions OIDC → ECR → SSM; Terraform.

---

## 9. Khung tài liệu cho mỗi bài toán (design doc rút gọn)

Dựa trên Why/What/How của [S5](https://eugeneyan.com/writing/ml-design-docs/), AWS ML Lens [S1](https://docs.aws.amazon.com/wellarchitected/latest/machine-learning-lens/ml-lifecycle-phase-business-goal.html), và Model Card [S19](https://arxiv.org/abs/1810.03993):

```md
## Bài toán N: <tên bài toán sản phẩm, không phải tên công nghệ>

### 1. Why — Vấn đề
- Ai gặp vấn đề? Vấn đề cụ thể là gì? Hậu quả nếu không giải?
- Ràng buộc: độ trễ, chi phí, ngôn ngữ (tiếng Việt), quy mô dữ liệu.

### 2. What — Thành công trông như thế nào
| Metric business | Metric offline | Metric hệ thống |
- Baseline không-ML / đơn giản nhất là gì? Đạt bao nhiêu?

### 3. Ngành giải bài toán này thế nào
- Pattern chuẩn + sản phẩm tương tự (kèm nguồn).

### 4. How — Giải pháp
- Sơ đồ luồng (1 hình).
- Mỗi kỹ thuật: **vì sao chọn** + **phương án đơn giản hơn đã cân nhắc** + **vì sao chưa đủ**.

### 5. Kết quả
| Phương án | Metric 1 | Metric 2 | Latency |
| Baseline  |          |          |         |
| v1        |          |          |         |
| Hiện tại  |          |          |         |

### 6. Quyết định & bài học (link ADR)
### 7. Giới hạn & hướng phát triển
### 8. Code: <đường dẫn thư mục>
```

**Nguồn “vàng” có sẵn trong repo:** các comment `Bug thật: …` (reranker tiếng Anh → đa ngôn ngữ; LTR lệ thuộc `category_match` → ensemble; Router ép `kb_search`; hardcode password Feast…). Mỗi comment như vậy nên thành một ADR (`docs/adr/NNNN-<tên>.md`: Bối cảnh → Lựa chọn → Quyết định → Hệ quả). Code comment thì rút gọn lại.

---

## 10. Bố cục README mới

```txt
1. Tóm tắt — 3–4 câu: bài toán sản phẩm + hệ thống làm được gì + 3 con số nổi bật
2. Demo (GIF)
3. Kiến trúc tổng — 1 sơ đồ, tô màu theo 6 bài toán
4. 6 bài toán & cách giải — mỗi bài 1 mục ngắn theo khung mục 9, link sang docs/problems/NN-*.md
5. Kết quả tổng hợp — bảng metric (offline, RAGAS, latency, chi phí)
6. Mức trưởng thành MLOps — tự đánh giá theo Google levels [S6] + ML Test Score [S12]
7. Chạy thử nhanh — make up-infra && make up-app
8. Cấu trúc thư mục — ánh xạ bài toán → thư mục
9. Dữ liệu — nguồn, phần nào crawl thật, phần nào sinh giả lập (generate_fake_data.py)
10. Giới hạn & hướng phát triển
11. Tài liệu — docs/problems/, docs/adr/, docs/model_cards/, hướng dẫn deploy
```

Hướng dẫn Terraform/CI/CD/Compose chi tiết chuyển sang `docs/deploy/`.

**Cấu trúc `docs/` đề xuất:**
```txt
docs/
├── problems/
│   ├── 01-personalized-recommendation.md
│   ├── 02-realtime-feedback.md
│   ├── 03-shopping-assistant.md
│   ├── 04-llm-cost-safety.md
│   ├── 05-trusted-data.md
│   └── 06-ml-reliability.md
├── adr/
├── model_cards/
├── deploy/
├── ml_test_score.md
└── image/
```

---

## 11. Checklist việc cần làm

**Đo đạc (quan trọng nhất, làm trước khi viết):**
- [ ] Bảng baseline gợi ý: Popularity, ItemKNN, Two-Tower, Ensemble — NDCG@10, Recall@50 [S16](https://arxiv.org/abs/1907.06902)
- [ ] F1 PhoBERT so với baseline đơn giản
- [ ] Freshness end-to-end của luồng review → gợi ý (p95)
- [ ] RAGAS trước/sau các quyết định chính [S18](https://arxiv.org/abs/2309.15217)
- [ ] p95 latency + chi phí cho recsys-api, agent-api (từ báo cáo loadtest)
- [ ] So sánh chi phí LLM: API / Ollama / vLLM

**Thiết kế:**
- [ ] Tách tầng Filtering tường minh trong recsys [S8](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin), [S14](https://medium.com/nvidia-merlin/recommender-systems-not-just-recommender-models-485c161c755e)
- [ ] Kiểm tra/áp dụng logQ correction cho Two-Tower [S15](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/)
- [ ] Gọi đúng tên “routing workflow” cho agent, trích [S4](https://www.anthropic.com/engineering/building-effective-agents)

**Tài liệu:**
- [ ] 6 file `docs/problems/*.md` theo khung mục 9
- [ ] ADR cho từng quyết định “Bug thật”
- [ ] Model card cho Two-Tower, SASRec, PhoBERT [S19](https://arxiv.org/abs/1810.03993)
- [ ] Tự chấm ML Test Score [S12](https://research.google/pubs/pub46555/) + mức MLOps [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning)
- [ ] Ghi rõ phần dữ liệu thật và dữ liệu giả lập
- [ ] Viết lại README theo mục 10

---

## Nguồn tham khảo

| Mã | Nguồn | Loại |
|---|---|---|
| [S1](https://docs.aws.amazon.com/wellarchitected/latest/machine-learning-lens/ml-lifecycle-phase-business-goal.html) | AWS — Well-Architected Machine Learning Lens: *ML lifecycle phase – Business goal*. <https://docs.aws.amazon.com/wellarchitected/latest/machine-learning-lens/ml-lifecycle-phase-business-goal.html> · Tổng quan vòng đời: <https://docs.aws.amazon.com/wellarchitected/latest/machine-learning-lens/machine-learning-lifecycle.html> | Tài liệu chính thức AWS |
| [S2](https://developers.google.com/machine-learning/guides/rules-of-ml) | Martin Zinkevich (Google) — *Rules of Machine Learning: Best Practices for ML Engineering*. <https://developers.google.com/machine-learning/guides/rules-of-ml> | Hướng dẫn Google |
| [S3](https://eugeneyan.com/writing/first-rule-of-ml/) | Eugene Yan — *The First Rule of Machine Learning: Start without Machine Learning*. <https://eugeneyan.com/writing/first-rule-of-ml/> | Blog (Applied Scientist, Amazon) |
| [S4](https://www.anthropic.com/engineering/building-effective-agents) | Anthropic — *Building effective agents*. <https://www.anthropic.com/engineering/building-effective-agents> | Blog kỹ thuật |
| [S5](https://eugeneyan.com/writing/ml-design-docs/) | Eugene Yan — *How to Write Design Docs for Machine Learning Systems*. <https://eugeneyan.com/writing/ml-design-docs/> · Template: <https://github.com/eugeneyan/ml-design-docs> | Blog + template |
| [S6](https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning) | Google Cloud — *MLOps: Continuous delivery and automation pipelines in machine learning*. <https://docs.cloud.google.com/architecture/mlops-continuous-delivery-and-automation-pipelines-in-machine-learning> | Tài liệu kiến trúc Google |
| [S7](https://docs.aws.amazon.com/personalize/latest/dg/filter.html) | AWS — Amazon Personalize: *Filtering recommendations and user segments*. <https://docs.aws.amazon.com/personalize/latest/dg/filter.html> · *Use case and recipe features* (real-time personalization, exploration): <https://docs.aws.amazon.com/personalize/latest/dg/use-case-recipe-features.html> | Tài liệu sản phẩm AWS |
| [S8](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin) | NVIDIA — *Offline to Online: Feature Storage for Real-time Recommendation Systems with NVIDIA Merlin* (mô tả 4 tầng). <https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin> | Blog kỹ thuật NVIDIA |
| [S9](https://docs.aws.amazon.com/personalize/latest/dg/recording-events.html) | AWS — Amazon Personalize: *Recording real-time events to influence recommendations*. <https://docs.aws.amazon.com/personalize/latest/dg/recording-events.html> | Tài liệu sản phẩm AWS |
| [S10](https://spectrum.ieee.org/amazon-rufus) | IEEE Spectrum — *How Amazon built Rufus* (bài của Amazon). <https://spectrum.ieee.org/amazon-rufus> | Bài kỹ thuật |
| [S11](https://www.aboutamazon.com/news/retail/amazon-rufus) | About Amazon — *Amazon Rufus*. <https://www.aboutamazon.com/news/retail/amazon-rufus> | Thông cáo sản phẩm |
| [S12](https://research.google/pubs/pub46555/) | Breck, Cai, Nielsen, Salib, Sculley (Google) — *The ML Test Score: A Rubric for ML Production Readiness and Technical Debt Reduction*, IEEE Big Data 2017. <https://research.google/pubs/pub46555/> | Paper |
| [S13](https://eugeneyan.com/writing/system-design-for-discovery/) | Eugene Yan — *System Design for Recommendations and Search*. <https://eugeneyan.com/writing/system-design-for-discovery/> | Blog |
| [S14](https://medium.com/nvidia-merlin/recommender-systems-not-just-recommender-models-485c161c755e) | Even Oldridge, Karl Byleen-Higley (NVIDIA Merlin) — *Recommender Systems, Not Just Recommender Models*. <https://medium.com/nvidia-merlin/recommender-systems-not-just-recommender-models-485c161c755e> | Blog kỹ thuật NVIDIA |
| [S15](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/) | Yi et al. (Google) — *Sampling-Bias-Corrected Neural Modeling for Large Corpus Item Recommendations*, RecSys 2019. <https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/> | Paper |
| [S16](https://arxiv.org/abs/1907.06902) | Ferrari Dacrema, Cremonesi, Jannach — *Are We Really Making Much Progress? A Worrying Analysis of Recent Neural Recommendation Approaches*, RecSys 2019 (Best Long Paper). <https://arxiv.org/abs/1907.06902> | Paper |
| [S17](https://developer.nvidia.com/blog/offline-to-online-feature-storage-for-real-time-recommendation-systems-with-nvidia-merlin) | (cùng bài S8) — phần offline → online feature store với Redis | Blog kỹ thuật NVIDIA |
| [S18](https://arxiv.org/abs/2309.15217) | Es, James, Espinosa-Anke, Schockaert — *RAGAS: Automated Evaluation of Retrieval Augmented Generation*. <https://arxiv.org/abs/2309.15217> | Paper |
| [S19](https://arxiv.org/abs/1810.03993) | Mitchell et al. (Google) — *Model Cards for Model Reporting*, FAT* 2019. <https://arxiv.org/abs/1810.03993> | Paper |
| [S20](https://arxiv.org/pdf/2307.11525) | Tóm tắt 9 mục của model card, trong *Model Reporting for Certifiable AI*. <https://arxiv.org/pdf/2307.11525> | Paper |

**Nên đọc thêm (chưa trích trực tiếp ở trên):**
- Sculley et al. — *Hidden Technical Debt in Machine Learning Systems*, NeurIPS 2015 (nguồn gốc hình “ML code chỉ là phần nhỏ” trong S6)
- Covington et al. — *Deep Neural Networks for YouTube Recommendations*, RecSys 2016 (kiến trúc 2 tầng kinh điển)
- Kang & McAuley — *Self-Attentive Sequential Recommendation (SASRec)*, ICDM 2018
- He et al. — *LightGCN*, SIGIR 2020
- Nguyen & Nguyen — *PhoBERT: Pre-trained language models for Vietnamese*, Findings of EMNLP 2020
- Kwon et al. — *Efficient Memory Management for LLM Serving with PagedAttention (vLLM)*, SOSP 2023
- Michael Nygard — *Documenting Architecture Decisions* (ADR)

> Lưu ý: phần “nên đọc thêm” là các paper gốc của kỹ thuật repo đang dùng; tôi ghi từ hiểu biết sẵn có, chưa mở lại để xác minh từng chi tiết. Hãy kiểm tra link trước khi trích vào README.
