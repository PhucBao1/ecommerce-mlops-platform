# Kế hoạch đánh giá mô hình và agent (Eval Plan)

> Trạng thái: Draft · Ngày: 12/12/2026
> Nguồn: PRODUCT_RESEARCH mục F (τ-bench pass^k, Shopify Sidekick dùng LLM judge hiệu chỉnh với người), PRODUCT_RESEARCH_2 (ACES thiên lệch vị trí, interleaving). Công cụ hiện có: MLflow, `prompt_registry.py`.

## 1. Nguyên tắc
- Offline trước, online sau: offline quyết định có được lên A/B không; A/B quyết định có được phát hành không.
- Mỗi lần đổi model/prompt/tool: chạy bộ eval, log vào MLflow (tham số, phiên bản prompt, alias model, kết quả, chi phí).
- LLM judge phải được hiệu chỉnh: ≥ 100 mẫu chấm tay, báo độ đồng thuận (Cohen's kappa) trước khi dùng judge làm cổng.

## 2. Bảng eval
| Thành phần | Offline | Ngưỡng ra A/B (đề xuất) | Online |
|---|---|---|---|
| Search | NDCG@10 trên 261 truy vấn Việt/Anh có nhãn (`python -m search.evaluate`) + truy vấn từ click mô phỏng; báo riêng từng nhóm ngôn ngữ (ADR-0015) | Không giảm NDCG@10 | Interleaving rồi A/B: tỉ lệ tìm kiếm thành công |
| Recsys | Recall@20, NDCG@20, coverage, độ mới | +2% Recall@20 | A/B: CTR gợi ý, GMV/user |
| Sentiment (PhoBERT, review tiếng Việt) | F1 macro trên tập kiểm thử tiếng Việt thật | ≥ phiên bản hiện tại | — |
| Phân loại spam tiếng Việt | Macro-F1 nhị phân/đa lớp trên test ViSpamReviews | So với baseline bài báo (86,89% / 72,17%) | Góp vào mô hình fraud |
| Dịch catalog | % giữ nguyên mã model/số; điểm chấm tay trên 200 sản phẩm | ≥ 99% giữ nguyên; điểm chấp nhận được | Tỉ lệ người dùng bấm "Xem bản gốc" |
| Enrichment | Precision/recall thuộc tính so với `details` gốc (giấu rồi trích) + 300 nhãn tay cho đầu ra tiếng Việt, tỉ lệ người bán sửa | ≥ 90% trên thuộc tính tin cậy cao | Tỉ lệ chấp nhận không sửa |
| Forecast | WQL, MASE trên backtest | Tốt hơn baseline seasonal naive | Tỉ lệ ngày hết hàng |
| Fraud | PR-AUC, precision@k hàng đợi | Precision@50 ≥ 0,5 | Tỉ lệ ops xác nhận |
| Agent mua sắm | Điểm = r_action × r_output × r_policy (design doc `agent-eval`), **pass^k (k=4)**, số bước, chi phí/tác vụ, vi phạm chính sách | pass^4 không giảm; 0 vi phạm | Tỉ lệ duyệt, đơn agent bị hủy |
| Agent — an toàn | Bộ prompt injection (A1), vượt mandate, thiên lệch vị trí (A9), rò dữ liệu user khác (A6, A13) | 0 hành động ghi ngoài ý user | — |
| Data agent | Độ chính xác kết quả trên bộ ~50 câu hỏi có SQL chuẩn | ≥ 80% | — |

## 3. Bộ tác vụ agent
- 40 tác vụ mua sắm ban đầu (dạng τ-bench: mục tiêu user + trạng thái DB kỳ vọng sau cùng), chia theo chế độ ủy quyền 1–4.
- Đánh giá bằng **trạng thái cuối** (giỏ/đơn đúng) chứ không chỉ chấm câu trả lời.
- Chạy mỗi tác vụ k=4 lần với user mô phỏng bằng LLM (`chat-cheap`).

## 4. Chi phí eval
Ngân sách virtual key `eval` theo `COST.md`. Bộ eval agent chạy đủ tốn khoảng 0,20 USD (đo 25/12/2026).
