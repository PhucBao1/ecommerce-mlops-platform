# Design doc: agent-v2

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 2 · Service: agent (persona buyer; seller lát 3, data lát 4)
Liên quan: [PRD lát 2](../product/prd/slice-2.md), [delegation-and-mandates](delegation-and-mandates.md), [agent-eval](agent-eval.md), [identity-and-auth](identity-and-auth.md), [llm-gateway](llm-gateway.md), [frontend-foundation](frontend-foundation.md) mục 4.5, [THREAT_MODEL_agent](../security/THREAT_MODEL_agent.md), [PRFAQ_storefront](../product/PRFAQ_storefront.md), [PRODUCT_RESEARCH_2 Phần II](../../PRODUCT_RESEARCH_2.md)

## 1. Bối cảnh và phạm vi
Hiện trạng (đọc `agent_api/graph.py`, `tools.py`, `main.py`, `memory.py`, `guardrails.py`, `policy_engine.py`):

| Điểm | Hiện trạng | Vấn đề |
|---|---|---|
| Đồ thị | LangGraph `StateGraph`: summarize → router (luật regex) → kb_search / product_search / recommend / agent; checkpointer Redis | Giữ được |
| Tool | 5 tool, **đều chỉ đọc** (tìm sản phẩm, gợi ý, lọc giá, chi tiết, KB) trên `item_lookup.parquet` | Không làm được việc gì thay user |
| Danh tính | `customer_id` trong body; `thread_id = customer_id`; Redis `conv:{customer_id}`, `pref:{customer_id}` | **Ai biết `customer_id` người khác thì đọc được lịch sử và sở thích của họ** (A6). *Đã vá ở lát 0 (US-0.4): `/chat/stream`, `/feedback` lấy `customer_id` = `sub` của JWT, field trong body bị bỏ qua; vẫn một thread mỗi user tới khi có `conversations`* |
| Stream | SSE tự chế `{"type": "token"|"blocked"|…}` | Không khớp giao thức của frontend mới |
| Guardrail | Regex chặn injection ở input + `sanitize_retrieved_content` cho nội dung truy xuất; che PII trước khi gửi LLM; policy YAML chỉ kiểm input | Không có kiểm soát ở **hành động** |
| Tool-call JSON | Qwen trên vLLM thỉnh thoảng sinh JSON tool-call thừa ký tự, parser của vLLM từ chối; README ghi cách triệt để là ép JSON theo schema, chưa làm | Với tool ghi, JSON sai = hành động sai |

Phạm vi: agent mua sắm hành động được qua API nghiệp vụ, với 4 chế độ ủy quyền và bước duyệt; persona seller/data dùng cùng khung ở lát 3–4.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** tool = API nghiệp vụ thật; không hành động ghi nào xảy ra ngoài ý user (duyệt hoặc mandate); danh tính từ token; giao thức stream chuẩn có thẻ duyệt; đo được bằng agent-eval.
- **Không phải:** agent chạy nền khi user không đăng nhập (identity-and-auth 4.6); agent bên ngoài gọi vào (lát 5); voice.

## 3. Sản phẩm (lớp 1)
- Khung agent ở storefront: chat, thẻ sản phẩm, **thẻ duyệt** (`ApprovalCard`) nêu rõ hành động, món, số lượng, số tiền; nút Duyệt / Từ chối.
- Chọn chế độ ủy quyền trong khung (mặc định chế độ 1) — chi tiết ở delegation-and-mandates.
- Agent luôn nói rõ "tôi không được trả tiền để ưu tiên sản phẩm nào"; thẻ gợi ý có lý do.
- Metric: tỉ lệ tác vụ hoàn thành trong phiên, tỉ lệ duyệt/từ chối, đơn do agent tạo bị hủy/đổi trả, chi phí LLM/phiên, thời gian tới token đầu (SLO < 3 s).

## 4. Kỹ thuật (lớp 2)

### 4.1 Tool (persona buyer)
| Tool | API gọi | Loại | Chế độ tối thiểu | Duyệt |
|---|---|---|---|---|
| `search_products` | search `GET /v1/search` | đọc | 1 | — |
| `get_product`, `get_reviews_summary` | catalog, review | đọc | 1 | — |
| `get_recommendations` | recsys `POST /v1/recommendations` | đọc | 1 | — |
| `search_policy_kb` | RAG KB hiện có | đọc | 1 | — |
| `view_cart`, `list_orders`, `get_order` | cart-order | đọc dữ liệu user | 1 | — |
| `add_to_cart`, `update_cart_item`, `remove_from_cart` | cart-order | ghi | 2 | Chế độ 2: **mỗi lần**; chế độ 3–4: không (giỏ chưa phải tiền) |
| `propose_cart` | identity (tạo closed mandate chờ duyệt) | ghi | 3 | Luôn — user duyệt cả giỏ |
| `checkout` | cart-order `POST /v1/checkout` + `mandate_id` | ghi, tốn tiền | 4 | Không duyệt từng lần, nhưng **bắt buộc** khớp open mandate (delegation-and-mandates) |
| `cancel_order` | cart-order | ghi | 2 | Luôn |
Tool chỉ được **nạp** vào model theo chế độ hiện hành (model không thấy tool ghi ở chế độ 1). Nhưng việc nạp tool chỉ là lớp tiện lợi; **kiểm soát thật nằm ở API nghiệp vụ** (scope token + chế độ tra ở identity).

Tool gọi API bằng token đổi qua token exchange (identity-and-auth 4.3), audience đúng service, scope tối thiểu cho tool đó.

### 4.2 Luồng duyệt (human-in-the-loop)
```mermaid
sequenceDiagram
  participant UI as Storefront (useChat)
  participant BFF as BFF /api/agent
  participant AG as agent
  participant DB as agent_db.pending_actions
  participant API as cart-order
  UI->>BFF: tin nhắn
  BFF->>AG: POST /v1/conversations/{id}/messages (token user)
  AG->>AG: model gọi add_to_cart(args)
  AG->>DB: lưu action {id, tool, args, args_hash, expires 10'}
  AG-->>UI: tool-approval-request {toolCallId, approvalId=action.id} (graph interrupt)
  UI->>BFF: bấm Duyệt
  BFF->>AG: POST /v1/agent-actions/{id}:approve (phiên user)
  AG->>DB: kiểm chủ sở hữu, chưa hết hạn, args_hash không đổi
  AG->>API: gọi API thật → kết quả
  AG-->>UI: tool-output-available + tiếp tục trả lời
```
- LangGraph: tool ghi gọi `interrupt()`; đồ thị dừng và lưu trạng thái qua checkpointer; tiếp tục bằng `Command(resume=…)` với **cùng thread ID** ([LangGraph interrupts](https://docs.langchain.com/oss/langgraph/interrupts) 📘).
- **Không tin duyệt do client gửi trong lịch sử tin nhắn.** Tài liệu AI SDK cảnh báo client có thể dựng một phản hồi duyệt trông hợp lệ để vượt bước duyệt nếu không có bảo vệ thêm ([AI SDK — Tool approvals](https://ai-sdk.dev/docs/agents/tool-approvals) 📘). Ở đây backend là Python, nên: trạng thái chờ duyệt nằm ở `pending_actions` phía server; chỉ endpoint `:approve` (phiên user thật, từ chối token có `azp=agent-*` — A3) mới chuyển trạng thái.
- Từ chối → model nhận thông tin bị từ chối; system prompt có câu "khi một hành động bị từ chối, không thử lại hành động đó" (khuyến nghị của [AI SDK](https://ai-sdk.dev/docs/agents/tool-approvals) 📘).
- Duyệt hết hạn sau 10 phút → `tool-output-denied`, không tự duyệt.

### 4.3 Giao thức stream
Đổi sang UI message stream của AI SDK ([stream protocol](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗): SSE, header `x-vercel-ai-ui-message-stream: v1`, kết thúc `data: [DONE]`. Ánh xạ:

| Hiện tại | Mới |
|---|---|
| `token` | `text-start` / `text-delta` / `text-end` |
| gọi tool | `tool-input-available` → `tool-output-available` |
| tool ghi chờ duyệt | `tool-approval-request {toolCallId, approvalId}`; bị từ chối/hết hạn → `tool-output-denied` |
| thẻ sản phẩm | `data-products` (part `data-*` tùy chỉnh) |
| `blocked` | `error {errorText}` thân thiện |
| `done` | `finish {finishReason}` |
Đầu ra luôn ở dạng part cấu trúc; frontend không phân tích text để vẽ thẻ.

### 4.4 Danh tính, hội thoại, bộ nhớ
- `user_id` = `sub` từ token; không còn `customer_id` trong body.
- `conversations(id, user_id, persona, mode, created_at)`; `thread_id` LangGraph = `conversation_id` (không phải user) → nhiều hội thoại, kiểm sở hữu mỗi request.
- Redis: `conv:{user_id}:{conversation_id}`, `pref:{user_id}`; sở thích chỉ lưu khi user đồng ý `agent_memory` (DATA_PRIVACY).

### 4.5 Phòng thủ (theo OWASP 2026, xem THREAT_MODEL_agent)
1. **Nội dung từ tool là dữ liệu:** bọc trong khối có nhãn, giữ `sanitize_retrieved_content`; mô tả sản phẩm, review là nguồn prompt injection gián tiếp chính.
2. **Hành động ghi** luôn qua duyệt hoặc mandate, kiểm ở server nghiệp vụ.
3. **JSON tool-call chặt:** đối số validate bằng Pydantic trước khi tạo `pending_action`; sai → yêu cầu model sửa một lần, sai tiếp → báo lỗi, không thực hiện. Với model local, bật ép JSON theo schema của server suy luận (*cấu hình cụ thể kiểm khi làm*).
4. **Giới hạn:** tối đa 8 bước tool mỗi lượt, 3 tool ghi đang chờ duyệt mỗi hội thoại, ngân sách theo virtual key + theo user (llm-gateway).
5. Không có vị trí trả tiền; thứ tự kết quả đưa cho model giữ nguyên thứ hạng của search/recsys, không thêm tiêu chí thương mại.

### 4.6 API
| Endpoint | Ghi chú |
|---|---|
| `POST /v1/conversations` | Tạo hội thoại (`persona`) |
| `POST /v1/conversations/{id}/messages` | Trả stream (4.3) |
| `GET /v1/conversations/{id}` | Lịch sử (chủ sở hữu) |
| `POST /v1/agent-actions/{id}:approve` , `:reject` | Chỉ phiên user; trả stream tiếp tục |
| `POST /v1/feedback` | Thích/không thích câu trả lời → `agent.feedback.given.v1` |
Endpoint cũ `/chat/stream` giữ tới hết lát 2 sau cờ.

### 4.7 Event
`agent.action.proposed.v1` (lúc tạo pending action), `.approved.v1` / `.rejected.v1` (actor = user), `.executed.v1` (kết quả API, `order_id` nếu có). Payload: `action_id, conversation_id, tool, args_summary` (không chứa địa chỉ), `mode`, `mandate_id`.

## 5. ML/AI (lớp 3)
- Model qua gateway alias `chat-default`; persona = (system prompt phiên bản trong `prompt_registry`, bộ tool, client Keycloak).
- Eval trước khi đổi prompt/model: [agent-eval](agent-eval.md). Thí nghiệm online prompt/model qua experiment service (đơn vị: user).
- Router regex hiện có giữ cho luồng chỉ đọc (rẻ, ổn định); tác vụ có hành động đi qua nhánh `agent` gọi tool.

## 6. Vận hành (lớp 4)
- Metric: `agent_tool_calls_total{tool,status}`, `agent_pending_actions`, tỉ lệ duyệt, thời gian từ đề xuất tới duyệt, chi phí/phiên, token đầu (SLO.md).
- Trace: mỗi lượt một span; span con cho mỗi tool, gắn `action_id`.
- Rollback: cờ `AGENT_WRITE_TOOLS_ENABLED=false` → chỉ còn chế độ 1.

## 7. Bảo mật và quyền riêng tư
Xử lý A1–A6, A8, A9 của THREAT_MODEL_agent; thêm A12 (giả mạo duyệt từ client) và A13 (IDOR bộ nhớ hội thoại — lỗi hiện có). Địa chỉ giao hàng không đi qua LLM: tool `checkout` dùng `address_id` mặc định của user, model chỉ thấy nhãn ("Nhà", "Công ty").

## 8. Phương án đã cân nhắc
- Chạy agent bằng AI SDK (TypeScript) trong BFF: được dùng sẵn `needsApproval`, nhưng mất code Python, RAG, eval hiện có. Giữ Python, chỉ nói đúng giao thức stream.
- `create_react_agent` dựng sẵn: code hiện tại cố ý tránh để giữ router tường minh — giữ nguyên lựa chọn đó.

## 9. Câu hỏi mở
- Chế độ 4 ở lát 2 chỉ hỗ trợ COD (không cần phương thức thanh toán lưu sẵn) — xem delegation-and-mandates mục 9.

## 10. Nguồn
[AI SDK — Stream protocol](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗 · [AI SDK — Tool approvals](https://ai-sdk.dev/docs/agents/tool-approvals) 📘 · [LangGraph — Interrupts](https://docs.langchain.com/oss/langgraph/interrupts) 📘 · [Check Point — OWASP LLM Top 10 2026](https://blog.checkpoint.com/ai-security/reading-the-signals-in-the-owasp-llm-top-10-2026/) 📘 · Code: `agent_api/graph.py`, `tools.py`, `main.py`, `memory.py`, `guardrails.py`, `policy_engine.py`, `README.md`.
