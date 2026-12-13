# Báo cáo đối chiếu — Đợt 2, lát cắt 2

> Trạng thái: Final · Ngày: 12/12/2026 · Phạm vi: 4 design doc lát 2 + các tài liệu bị ảnh hưởng (67 file)

## 1. Đã làm trước khi viết
Phiên làm việc này bắt đầu sau một thời gian nghỉ → **đọc lại code và tra lại nguồn**, không dùng kết quả cũ.

| Design doc | Code đọc lại | Nguồn đọc |
|---|---|---|
| agent-v2 | `graph.py`, `tools.py`, `main.py`, `memory.py`, `guardrails.py`, `policy_engine.py`, `README.md`, `prompts/system_v1.txt` | AI SDK stream protocol (đọc lại), AI SDK tool approvals, LangGraph interrupts, OWASP LLM Top 10 2026 (bài Check Point) |
| delegation-and-mandates | — | AP2 specification v0.2 (đọc trang đặc tả) |
| agent-eval | `eval/eval_dataset.py`, `deepeval_eval.py` | τ-bench (abstract + thân bài) |
| notification | — | Không research thêm |

## 2. Phát hiện từ code và nguồn
| # | Phát hiện | Xử lý |
|---|---|---|
| F13 | **Lỗi bảo mật hiện có:** bộ nhớ hội thoại và sở thích khóa theo `customer_id` lấy từ body; `thread_id` LangGraph cũng là `customer_id` → ai biết ID người khác đọc được lịch sử của họ | THREAT_MODEL_agent A13; agent-v2 mục 4.4 |
| F14 | Mọi tool agent hiện chỉ đọc | agent-v2 mục 4.1 thêm tool ghi theo chế độ |
| F15 | Qwen trên vLLM sinh JSON tool-call lỗi định dạng (README đã ghi, chưa sửa) | Validate Pydantic + ép JSON theo schema cho tool ghi |
| F16 | AI SDK cảnh báo client có thể dựng phản hồi "đã duyệt" giả | Trạng thái duyệt lưu ở server; THREAT_MODEL_agent A12 |
| F17 | **AP2 v0.2 đổi tên mandate**: chỉ còn Checkout Mandate và Payment Mandate, dạng mở/đóng; "Intent/Cart Mandate" là tên bản đầu | GLOSSARY, ARCHITECTURE_V2 mục 8, THREAT_MODEL_agent đổi sang mở/đóng |
| F18 | **OWASP LLM Top 10 bản 2026** đã ra: excessive agency từ LLM06 lên LLM03; Hidden Context Exposure (LLM08) thay System Prompt Leakage | THREAT_MODEL_agent gắn mã OWASP 2026 |
| F19 | τ-bench lưu ý điểm r=1 có thể bỏ sót vi phạm chính sách (hành động không có xác nhận) | agent-eval thêm r_policy |
| F20 | Bộ eval hiện có (100 câu) chỉ chấm câu trả lời, không chấm kết quả hành động | agent-eval: bộ tác vụ chấm trạng thái cuối, giữ 100 câu làm bộ riêng |

## 3. Mâu thuẫn tìm được và cách giải
| # | Mâu thuẫn | Giữa | Quyết định |
|---|---|---|---|
| M22 | Bảng `mandates` thuộc agent (kiến trúc) hay identity (design) | ARCHITECTURE_V2 mục 4 ↔ delegation-and-mandates | **identity** (miền đồng ý/ủy quyền; agent không được tự sở hữu bằng chứng đồng ý của chính nó). Agent giữ `pending_actions` |
| M23 | PRFAQ: chế độ 4 "đơn phải khớp đúng món đã duyệt" — thực ra chế độ 4 duyệt trước **ràng buộc**, chế độ 3 mới duyệt đúng giỏ | PRFAQ_storefront ↔ delegation-and-mandates | Viết lại câu FAQ |
| M24 | THREAT_MODEL A1: "tool ghi luôn cần duyệt ở chế độ 1–3" — chế độ 1 không có tool ghi, chế độ 3 sửa giỏ không duyệt từng món | THREAT_MODEL_agent ↔ agent-v2 | Viết lại theo từng chế độ |
| M25 | checkout-saga mô tả kiểm "cart mandate" kiểu cũ | checkout-saga ↔ delegation-and-mandates | Đổi sang `:authorize` mandate mở → mandate đóng |
| M26 | Thiếu `order.order.shipped/delivered.v1` trong danh mục event (trạng thái có trong saga, notification cần) | EVENT_GUIDELINES ↔ checkout-saga, notification | Thêm vào danh mục |
| M27 | DOCUMENTATION_PLAN gọi doc là `agent-eval-env`, ROADMAP gọi `agent-eval` | DOCUMENTATION_PLAN ↔ ROADMAP | Theo ROADMAP |
| M28 | Persona P2 "mua lại hằng tháng" cần agent chạy nền — không làm được ở lát 2 | PERSONAS ↔ identity-and-auth 4.6 | Ghi giới hạn vào PERSONAS |
| M29 | Thiếu component cho duyệt mandate và chuông thông báo | DESIGN_SYSTEM ↔ delegation-and-mandates, notification | Thêm `MandateCard`, `NotificationBell` |

## 4. Kiểm tra tự động
`python scripts/check_docs.py --require-slices 0,1,2`

| Lần chạy | Kết quả |
|---|---|
| Sau khi viết và sửa (trước khi có báo cáo này) | 1 lỗi: link từ `docs/README.md` tới báo cáo lát 2 chưa tồn tại — đúng như dự kiến |
| Sau khi có báo cáo | 67 file · **0 lỗi** |

## 5. Còn chưa kiểm được
- Danh sách OWASP 2026 đầy đủ trên genai.owasp.org và OWASP Top 10 cho ứng dụng agentic — mới đọc qua bài phân tích.
- Cách ép JSON theo schema cho tool-call trên vLLM/Ollama — kiểm khi làm.
- Hộp thư giả cho email dev (Mailpit) — chưa research.
- Chế độ 4 chỉ hỗ trợ COD ở lát 2; trả trước tự động cần ví giả lập hoặc sandbox (lát 5).
