# Design doc: search

Trạng thái: Implemented (lát 1; interleaving chưa làm) · Ngày: 12/12/2026 · Lát cắt: 1 · Service: search
Liên quan: [PRD lát 1](../product/prd/slice-1.md), [catalog](catalog.md), [ADR-0015](../architecture/adr/0015-english-product-content.md), [tracking-and-experiment](tracking-and-experiment.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [PRODUCT_RESEARCH mục A](../../PRODUCT_RESEARCH.md), [SLO](../operations/slo/SLO.md)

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

### 4.1 Chỉ mục (`search_db`, Postgres + pgvector + pg_trgm)
`search_documents(product_id, title, brand, category_id, category_path, attrs_text, price_cents, in_stock, rating_count, tsv, head_tsv, embedding vector(384), version)`, `variant_stock(variant_id, available, version)`.
- Nội dung tiếng Anh (ADR-0015): `tsv` dùng cấu hình `english`, trọng số A = tiêu đề, B = brand + danh mục, C = tính năng/thuộc tính. `head_tsv` chỉ gồm A và B, cho bước khớp một phần.
- Cập nhật bằng consumer `catalog.product.upserted.v1` (bỏ event có `version` cũ hơn) và event tồn kho (`in_stock`).
- `embedding`: model câu **đa ngôn ngữ** để truy vấn tiếng Việt và sản phẩm tiếng Anh nằm chung không gian: `intfloat/multilingual-e5-small` (384 chiều), tiền tố `query: ` / `passage: `, giấy phép MIT. Chạy bản ONNX int8 trên CPU (118 MB, cosine với bản fp32 ≥ 0,994, ~5 ms mỗi truy vấn); file model ghim theo commit và nằm sẵn trong image ở `/app/model`. Model tiếng Việt agent đang dùng không hợp với văn bản tiếng Anh; agent chuyển sang API search ở lát 2.

### 4.2 Truy vấn tiếng Việt trên nội dung tiếng Anh
- **Từ điển Việt → Anh** `configs/search/vi_en_terms.yaml` (danh mục, loại sản phẩm, thuộc tính hay gặp): khóa lưu dạng **đã bỏ dấu**, khớp cụm dài nhất trước. "tai nghe chống ồn" và "tai nghe chong on" vì vậy ra cùng từ khóa tiếng Anh.
- Bỏ dấu có thể gộp hai từ khác nghĩa ("bàn" / "bán"): khi truy vấn có dấu thì đối chiếu dạng có dấu trước, truy vấn không dấu lấy nghĩa mua sắm.
- Phần không có trong từ điển giữ nguyên (tên model, brand, tiếng Anh) và dựa thêm vào nhánh vector.
- Nhánh vector nhận phần đã dịch (từ không có trong từ điển giữ nguyên), nên có dấu và không dấu ra gần như cùng một câu.

### 4.3 Luồng truy vấn
1. **Chuẩn hóa:** Unicode NFC, chữ thường, gộp khoảng trắng.
2. **Hiểu truy vấn (luật):** tách ràng buộc giá bằng USD ("dưới $50", "dưới 50 đô", "50 usd", "50$", "under 50", "từ 20 đến 40 đô") → cent; số đứng một mình không có đơn vị tiền thì **không** coi là giá ("sạc 65W", "iPhone 15"), brand (từ điển brand trong catalog), từ khóa Việt → Anh (4.2). Phần còn lại là truy vấn chữ.
3. **Truy xuất hai nhánh** (cùng bộ lọc `in_stock`, giá, danh mục):
   - Từ khóa, top 100: sản phẩm khớp **đủ** mọi từ trên `tsv` đứng trước, còn chỗ thì thêm sản phẩm khớp một phần trên `head_tsv`; trong mỗi nhóm xếp theo `ts_rank`. Chấm khớp một phần trên toàn văn mất ~70 ms, trên `head_tsv` ~5 ms.
   - Vector: top 100 theo khoảng cách cosine (chỉ mục HNSW), bỏ sản phẩm có độ giống < 0,83. Truy vấn vô nghĩa cao nhất 0,82, truy vấn thật thấp nhất 0,834 (đo trên 20.000 sản phẩm).
   - **Hai nhánh chạy song song.** Nhánh vector có luồng và nhóm kết nối riêng: lấy kết nối thứ hai từ nhóm chung thì lúc đông các request chờ lẫn nhau tới khi hết giờ. Vector của câu tìm giữ trong bộ nhớ (4.096 câu), nên đổi bộ lọc không phải tính lại.
4. **Gộp bằng Reciprocal Rank Fusion:** điểm = Σ w/(k + hạng), **k = 20, vector có trọng số 2** (chọn bằng đo, mục 5). Truy vấn có mã model ("wh-1000xm4") thì vector chỉ có trọng số 0,3 để khớp chữ quyết định. Hybrid search trong Postgres gồm tsvector + pgvector gộp bằng RRF là mẫu chuẩn được nhiều nhà cung cấp mô tả ([Supabase](https://supabase.com/docs/guides/ai/hybrid-search) 📘, [DigitalOcean](https://docs.digitalocean.com/products/vector-databases/postgresql/how-to/use-hybrid-search/) 📘); DigitalOcean khuyên giữ hằng số 60 trừ khi đã đo được giá trị tốt hơn trên dữ liệu của mình.
5. **Xếp hạng lại (lát 1 đơn giản):** cộng nhẹ theo `popularity` và còn hàng; LTR (XGBoost đã có trong recsys) là ranker v2 thử qua A/B.
6. Trả `search_request_id`, `ranker_version`; phát `search.query.served.v1` (truy vấn, top 20 ID, ranker, thời gian).

**Lọc + HNSW:** lọc chặt (ví dụ một brand hiếm) có thể làm nhánh vector trả ít hơn 100 kết quả. Dùng `hnsw.iterative_scan = relaxed_order` của pgvector 0.8 để quét tiếp tới khi đủ.

### 4.4 API
| Endpoint | Mô tả |
|---|---|
| `GET /v1/search?q=&category_id=&min_price=&max_price=&brand=&in_stock=&sort=&page_token=` | Kết quả + facet (đếm theo brand, danh mục, khoảng giá) |
| `GET /v1/search/suggest?q=` | Gợi ý khi gõ: tiền tố trên tiêu đề/brand (`pg_trgm`), tối đa 8 |
Biến thể ranker lấy từ experiment service theo `user_id`/`session_id`.

## 5. ML/AI (lớp 3)
- Bộ đánh giá: 200 truy vấn (tiếng Việt có dấu, không dấu, tiếng Anh) gán nhãn độ liên quan 0–3 + truy vấn suy ra từ click mô phỏng; chỉ số NDCG@10, Recall@50, tỉ lệ không có kết quả (EVAL_PLAN). Báo riêng từng nhóm ngôn ngữ. Nhãn nháp do Claude chấm, ghi `labeler: machine`; chỉ kết luận AC sau khi chủ dự án duyệt.
- So sánh offline: chỉ-từ-khóa vs chỉ-vector vs hybrid. Ranker mới lên online qua **interleaving** trước, rồi A/B (tracking-and-experiment).


**Kết quả đo 24/12/2026** (20.000 sản phẩm, 87 ý định × 3 cách gõ = 261 truy vấn, `configs/eval/search_queries.yaml`, **nhãn máy, chưa được duyệt**). Trọng số chọn trên nửa số ý định, cột cuối là nửa còn lại:

| Ranker | Có dấu | Không dấu | Tiếng Anh | Tất cả | Nửa giữ lại |
|---|---|---|---|---|---|
| Từ khóa | 0,806 | 0,797 | 0,815 | 0,806 | 0,846 |
| Vector | 0,859 | 0,855 | 0,856 | 0,857 | 0,886 |
| Hybrid | 0,867 | 0,860 | 0,864 | 0,864 | 0,886 |

- US-1.1 AC1: hybrid hơn từ khóa 0,039 trên nửa giữ lại (KTC 95% 0,003–0,077, lấy mẫu lại theo ý định). Hybrid **không** hơn vector trên nửa giữ lại; lý do giữ nhánh từ khóa là mã model.
- US-1.1 AC2: top 10 trùng trung bình 96%; 83/87 ý định đạt ≥ 80%.
- US-1.1 AC3: 288/300 truy vấn "brand + mã model" lấy từ tiêu đề có sản phẩm mang mã đó trong top 3 (96%).
- US-1.1 AC4: 1.000 truy vấn khác nhau, 8 luồng, máy dev: p50 151 ms, p95 222 ms, p99 260 ms (`tools/loadtest/search.py`). Sau khi cho hai nhánh chạy song song: xem mục 6.
- Với 2.000 sản phẩm hybrid không hơn từ khóa (0,775 so với 0,776): catalog nhỏ thì bộ truy vấn này không phân biệt được ranker.
- Yếu nhất: "miếng lót chuột", "máy lọc không khí", "máy pha cà phê", "insulated tumbler". Cần người xem lại nhãn trước khi chỉnh tiếp.

## 6. Vận hành (lớp 4)
- SLO: < 300 ms ở 99% request. Đo riêng độ trễ hai nhánh; runbook RB-05.
- Giảm độ trễ hybrid 24/12/2026: chạy song song hai nhánh, giữ lại vector của câu tìm, bỏ lượt đọc riêng cho độ phổ biến và tồn kho, không tải đoạn mô tả dài. Thứ hạng giống hệt bản trước trên 2.592 phép so (432 câu tìm, ba ranker, có và không lọc còn hàng). p99 với `tools/loadtest/search.py` cùng buổi: trước 384 và 240 ms, sau 328, 190 và 233 ms; lần đầu của mỗi nhóm là lúc máy còn bận hoặc vừa bật lại container, và đều vượt 300 ms. Phần chậm thêm so với từ khóa còn 13,7% trong A/B, trước đó 34%.
- Cache kết quả theo (truy vấn chuẩn hóa, bộ lọc, ranker) 60 s.
- Reindex toàn bộ: dừng `search-worker`, đặt offset của group `search-index` về `earliest`, xóa `processed_events` của group rồi chạy lại. ~35 sản phẩm/giây trên máy dev (20.000 sản phẩm khoảng 10 phút). Đổi model embedding cần bảng mới rồi đổi tên; chưa làm.

## 7. Bảo mật và quyền riêng tư
- Truy vấn có thể chứa thông tin cá nhân (người dùng gõ SĐT…): log truy vấn qua bộ lọc che; `search.query.served.v1` lưu truy vấn đã che.
- Giới hạn độ dài truy vấn (200 ký tự), rate limit ở Traefik.

## 8. Phương án đã cân nhắc
- OpenSearch: thêm một hệ nặng phải vận hành; xem lại nếu NDCG không đạt.
- Dịch truy vấn bằng model (Opus-MT): để dự phòng nếu từ điển + vector không đạt US-1.1 AC2; thêm độ trễ cho mỗi truy vấn.
- Chỉ vector (như agent hiện tại): yếu với tên model/mã sản phẩm chính xác ("iPhone 15 Pro Max 256GB") — đây là lý do chính để làm hybrid.

- Cộng điểm đã chuẩn hóa thay cho RRF: trên nửa giữ lại NDCG@10 0,895 so với 0,886, chênh +0,009 (KTC 95% −0,005 đến +0,031), chưa kết luận được. Thử lại sau khi bộ nhãn được duyệt ([PRODUCT_RESEARCH_4](../../PRODUCT_RESEARCH_4.md) mục 5.1).

## 9. Câu hỏi mở
- Từ điển phủ bao nhiêu truy vấn thật? Đo bằng log truy vấn không khớp từ nào.

## 10. Nguồn
[Supabase — Hybrid search](https://supabase.com/docs/guides/ai/hybrid-search) 📘 · [DigitalOcean — Hybrid search](https://docs.digitalocean.com/products/vector-databases/postgresql/how-to/use-hybrid-search/) 📘 · Code: `agent_api/rag.py`, `agent_api/tools.py`.

Bài gốc: RRF — [Cormack và cộng sự, SIGIR 2009](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf) 📘 (`k = 60` gần tốt nhất nhưng không nhạy; trọng số theo nhánh là phần dự án thêm) · Embedding — [Multilingual E5](https://arxiv.org/abs/2402.05672) 📙. So sánh cách dùng: [PRODUCT_RESEARCH_3](../../PRODUCT_RESEARCH_3.md) mục 9.
