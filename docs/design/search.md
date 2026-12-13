# Design doc: search

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 1 · Service: search
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [catalog](catalog.md), [tracking-and-experiment](tracking-and-experiment.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục A](../../PRODUCT_RESEARCH.md), [SLO](../operations/slo/SLO.md)

## 1. Bối cảnh và phạm vi
- Hiện tại: agent tìm sản phẩm bằng RAG vector (Qdrant/FAISS) trên parquet; không có ô tìm kiếm cho người mua.
- Người dùng Việt gõ cả có dấu lẫn không dấu ("dien thoai samsung"), câu đời thường kèm ràng buộc giá ("tai nghe chống ồn dưới $80"). Giá trong catalog là USD (ADR-0013) nên người dùng sẽ gõ giá bằng đô.
- Phạm vi lát 1: tìm kiếm hybrid + lọc + gợi ý khi gõ; hiểu truy vấn bằng luật. Hiểu truy vấn bằng LLM để sau (theo hướng Instacart trong PRODUCT_RESEARCH).

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** NDCG@10 vượt baseline chỉ-từ-khóa trên bộ truy vấn có nhãn; p99 < 300 ms; thay ranker qua experiment service.
- **Không phải:** Elasticsearch/OpenSearch (một hệ nữa phải vận hành); quảng cáo trong kết quả.

## 3. Sản phẩm (lớp 1)
Ô tìm kiếm có gợi ý; trang kết quả có lọc (danh mục, khoảng giá, brand, còn hàng) và sắp xếp; trang "không có kết quả" gợi ý truy vấn gần nhất. Metric: tỉ lệ tìm kiếm thành công (có click trong 30 s), tỉ lệ không có kết quả, CTR theo vị trí.

## 4. Kỹ thuật (lớp 2)

### 4.1 Chỉ mục (`search_db`, Postgres + pgvector + unaccent + pg_trgm)
`search_documents(product_id, title_vi, title_en, brand, category_path, attrs_text, price_cents, in_stock, popularity, tsv_accent tsvector, tsv_plain tsvector, tsv_en tsvector, embedding vector(d), version)`.
- Văn bản tiếng Việt là **bản dịch máy** (data-foundation 4.2): lỗi dịch làm giảm khớp từ khóa → giữ thêm `tsv_en` (cấu hình `english`) trên tiêu đề gốc để khớp tên model/brand/thông số và truy vấn gõ tiếng Anh (người Việt hay gõ "tai nghe bluetooth noise cancelling"). Mã model và số được giữ nguyên khi dịch nên khớp được ở cả hai.
- Cập nhật bằng consumer `catalog.product.upserted.v1` (bỏ event có `version` cũ hơn) và event tồn kho (`in_stock`).
- `embedding`: cùng mô hình tiếng Việt agent đang dùng (`dangvantuan/vietnamese-embedding`) để dùng chung với RAG; *số chiều kiểm khi làm*.

### 4.2 Tiếng Việt trong full-text search
- Postgres không có cấu hình FTS tiếng Việt sẵn; cách phổ biến là cấu hình dựa trên `simple` kèm từ điển `unaccent` ([ví dụ](https://hashnode-hub.vercel.app/posts/673ff1a9402eafe56a53f2bb) 📙). Theo [tài liệu Postgres](https://www.postgresql.org/docs/current/unaccent.html) 📗, `unaccent` là từ điển lọc bỏ dấu, đầu ra được chuyển tiếp sang từ điển sau → tìm kiếm không phân biệt dấu.
- **Rủi ro riêng của tiếng Việt:** bỏ dấu gộp các từ khác nghĩa ("bàn" / "bán", "đồng hồ" / "dong ho"). Vì vậy lưu **hai** tsvector: `tsv_accent` (cấu hình `simple`, giữ dấu) và `tsv_plain` (`simple` + `unaccent`). Truy vấn có dấu → khớp `tsv_accent` được trọng số cao hơn; truy vấn không dấu → dùng `tsv_plain`.
- Từ tiếng Việt nhiều âm tiết, tokenizer tách theo âm tiết → dùng `phraseto_tsquery` cho cụm 2–3 âm tiết để "điện thoại" không khớp lẻ "điện" + "thoại" ở hai chỗ khác nhau. *Ý kiến của tôi, cần đo bằng bộ đánh giá.*

### 4.3 Luồng truy vấn
1. **Chuẩn hóa:** Unicode NFC, chữ thường, gộp khoảng trắng.
2. **Hiểu truy vấn (luật):** tách ràng buộc giá bằng USD ("dưới $50", "dưới 50 đô", "50 usd", "50$", "under 50", "từ 20 đến 40 đô") → cent; số đứng một mình không có đơn vị tiền thì **không** coi là giá ("sạc 65W", "iPhone 15"), brand (từ điển brand trong catalog), danh mục (từ điển từ khóa → `category_id`). Phần còn lại là truy vấn chữ.
3. **Truy xuất hai nhánh** (cùng bộ lọc `in_stock`, giá, danh mục):
   - Từ khóa: top 100 theo `ts_rank_cd` trên `tsv_accent`/`tsv_plain`.
   - Vector: top 100 theo khoảng cách cosine (chỉ mục HNSW).
4. **Gộp bằng Reciprocal Rank Fusion:** điểm = Σ 1/(k + hạng), k = 60. Hybrid search trong Postgres gồm tsvector + pgvector gộp bằng RRF là mẫu chuẩn được nhiều nhà cung cấp mô tả ([Supabase](https://supabase.com/docs/guides/ai/hybrid-search) 📘, [DigitalOcean](https://docs.digitalocean.com/products/vector-databases/postgresql/how-to/use-hybrid-search/) 📘); DigitalOcean khuyên giữ hằng số 60 trừ khi đã đo được giá trị tốt hơn trên dữ liệu của mình.
5. **Xếp hạng lại (lát 1 đơn giản):** cộng nhẹ theo `popularity` và còn hàng; LTR (XGBoost đã có trong recsys) là ranker v2 thử qua A/B.
6. Trả `search_request_id`, `ranker_version`; phát `search.query.served.v1` (truy vấn, top 20 ID, ranker, thời gian).

**Lọc + HNSW:** lọc chặt (ví dụ một brand hiếm) có thể làm nhánh vector trả ít hơn 100 kết quả. Lát 1 chấp nhận (nhánh từ khóa bù); nếu đo thấy thiếu thì tăng `ef_search` hoặc lọc sau với k lớn hơn. *Kiểm bằng truy vấn kiểm thử.*

### 4.4 API
| Endpoint | Mô tả |
|---|---|
| `GET /v1/search?q=&category_id=&min_price=&max_price=&brand=&in_stock=&sort=&page_token=` | Kết quả + facet (đếm theo brand, danh mục, khoảng giá) |
| `GET /v1/search/suggest?q=` | Gợi ý khi gõ: tiền tố trên tiêu đề/brand (`pg_trgm`), tối đa 8 |
Biến thể ranker lấy từ experiment service theo `user_id`/`session_id`.

## 5. ML/AI (lớp 3)
- Bộ đánh giá: 200 truy vấn **tiếng Việt** gán nhãn tay (độ liên quan 0–3) trên catalog 20.000 sản phẩm + truy vấn suy ra từ click mô phỏng; chỉ số NDCG@10, Recall@50, tỉ lệ không có kết quả (EVAL_PLAN). Báo riêng nhóm truy vấn có lỗi do bản dịch (gán nhãn khi chấm).
- So sánh offline: chỉ-từ-khóa vs chỉ-vector vs hybrid. Ranker mới lên online qua **interleaving** trước, rồi A/B (tracking-and-experiment).

## 6. Vận hành (lớp 4)
- SLO: < 300 ms ở 99% request. Đo riêng độ trễ hai nhánh; runbook RB-05.
- Cache kết quả theo (truy vấn chuẩn hóa, bộ lọc, ranker) 60 s.
- Reindex toàn bộ: job đọc catalog theo lô, ghi bảng mới rồi đổi tên (không gián đoạn).

## 7. Bảo mật và quyền riêng tư
- Truy vấn có thể chứa thông tin cá nhân (người dùng gõ SĐT…): log truy vấn qua bộ lọc che; `search.query.served.v1` lưu truy vấn đã che.
- Giới hạn độ dài truy vấn (200 ký tự), rate limit ở Traefik.

## 8. Phương án đã cân nhắc
- OpenSearch: tiếng Việt tốt hơn với plugin phân tích, nhưng thêm một hệ nặng; xem lại nếu NDCG không đạt.
- Chỉ vector (như agent hiện tại): yếu với tên model/mã sản phẩm chính xác ("iPhone 15 Pro Max 256GB") — đây là lý do chính để làm hybrid.

## 9. Câu hỏi mở
- Tách từ tiếng Việt (word segmentation) trước khi index có cải thiện đáng kể không? Đo ở vòng tối ưu sau.

## 10. Nguồn
[PostgreSQL — unaccent](https://www.postgresql.org/docs/current/unaccent.html) 📗 · [Supabase — Hybrid search](https://supabase.com/docs/guides/ai/hybrid-search) 📘 · [DigitalOcean — Hybrid search](https://docs.digitalocean.com/products/vector-databases/postgresql/how-to/use-hybrid-search/) 📘 · [Vietnamese FTS on PostgreSQL](https://hashnode-hub.vercel.app/posts/673ff1a9402eafe56a53f2bb) 📙 · Code: `agent_api/rag.py`, `agent_api/tools.py`.
