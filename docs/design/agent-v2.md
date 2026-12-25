# Design doc: agent-v2

Trạng thái: Implemented (persona buyer; chữ đầu tiên chưa đạt SLO) · Ngày: 12/12/2026 · Lát cắt: 2 · Service: agent (persona buyer; seller lát 3, data lát 4)
Liên quan: [PRD lát 2](../product/prd/slice-2.md), [delegation-and-mandates](delegation-and-mandates.md), [agent-eval](agent-eval.md), [identity-and-auth](identity-and-auth.md), [llm-gateway](llm-gateway.md), [frontend-foundation](frontend-foundation.md) mục 4.5, [THREAT_MODEL_agent](../security/THREAT_MODEL_agent.md), [PRFAQ_storefront](../product/PRFAQ_storefront.md), [PRODUCT_RESEARCH_2 Phần II](../../PRODUCT_RESEARCH_2.md)

## 1. Bối cảnh và phạm vi
Hiện trạng **trước lát 2** (code này đã được viết lại, bảng giữ lại để hiểu lý do):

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
| `search_products` | search `GET /v1/search` (1–3 cách gọi tên hàng, tìm song song), catalog (tính năng chính) | đọc | 1 | — |
| `get_product`, `get_reviews` | catalog + tồn kho, review | đọc | 1 | — |
| `get_recommendations` | recommendation `POST /v1/recommendations` | đọc | 1 | — |
| `search_policies` | `kb-docs/policies/*.md` (4.8) | đọc | 1 | — |
| `view_cart`, `list_orders`, `get_order` | cart-order | đọc dữ liệu user | 1 | — |
| `add_to_cart`, `update_cart_item`, `remove_from_cart` | cart-order | ghi | 2 | Chế độ 2: **mỗi lần**; chế độ 3–4: không (giỏ chưa phải tiền) |
| `propose_cart` | identity (tạo closed mandate chờ duyệt) | ghi | 3 | Luôn — user duyệt cả giỏ |
| `get_purchase_limits` | identity, catalog (tên danh mục) | đọc | 4 | — |
| `checkout` | cart-order `POST /v1/checkout:by-mandate` | ghi, tốn tiền | 4 | Không duyệt từng lần, nhưng **bắt buộc** khớp mandate mở (delegation-and-mandates). Đặt đơn là đặt cả giỏ, nên món agent không tự thêm trong hội thoại này chỉ được đặt khi đã hỏi khách ở **lượt trước**; server ghi lại lần hỏi, không tin danh sách model tự khai |
| `cancel_order` | cart-order | ghi | 2 | Luôn |
Tool chỉ được **nạp** vào model theo chế độ hiện hành (model không thấy tool ghi ở chế độ 1). Nhưng việc nạp tool chỉ là lớp tiện lợi; **kiểm soát thật nằm ở API nghiệp vụ** (scope token + chế độ tra ở identity).

Tool gọi API bằng token đổi qua token exchange (identity-and-auth 4.3), audience đúng service, scope tối thiểu cho tool đó. API công khai (tìm kiếm, sản phẩm, đánh giá) gọi không kèm token. Token chỉ nằm trong `runtime context` của LangGraph, không vào checkpoint hay log; test đọc thẳng các bảng để kiểm.

Schema tool sinh từ model Pydantic, bật `strict`. Đối số sai → model nhận lỗi và gọi lại; không service nào được gọi với đối số chưa kiểm.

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
- Vòng đời: `PENDING` → `APPROVED` → `EXECUTED` hoặc `FAILED`; hoặc `REJECTED`, `EXPIRED`, `CANCELLED` (khách nhắn câu mới khi thẻ còn chờ). Chế độ 3–4 sửa giỏ không chờ duyệt nhưng vẫn ghi một dòng để tra lại.
- Kết quả đưa lại cho model luôn đọc từ `pending_actions`; `Command(resume=…)` không mang dữ liệu nào.
- Bấm Duyệt nhiều lần chỉ làm một lần: `Idempotency-Key` gửi tới API nghiệp vụ suy từ mã hành động. Service chết sau khi gọi API nhưng trước khi ghi kết quả thì bấm lại là an toàn.
- Nhiều thẻ trong một câu trả lời: model chỉ nói tiếp khi khách đã quyết hết.
- Không rõ API đã làm hay chưa (timeout) → `FAILED` kèm lời nhắn "chưa rõ", không báo là xong.
- `propose_cart`: giao diện gọi identity `:approve` cho mandate trước, rồi agent `:approve`. Agent không có quyền duyệt mandate, chỉ hỏi lại trạng thái.
- LangGraph: tool ghi gọi `interrupt()`; đồ thị dừng và lưu trạng thái qua checkpointer; tiếp tục bằng `Command(resume=…)` với **cùng thread ID** ([LangGraph interrupts](https://docs.langchain.com/oss/langgraph/interrupts) 📘).
- **Không tin duyệt do client gửi trong lịch sử tin nhắn.** Tài liệu AI SDK cảnh báo client có thể dựng một phản hồi duyệt trông hợp lệ để vượt bước duyệt nếu không có bảo vệ thêm ([AI SDK — Tool approvals](https://ai-sdk.dev/docs/agents/tool-approvals) 📘). Ở đây backend là Python, nên: trạng thái chờ duyệt nằm ở `pending_actions` phía server; chỉ endpoint `:approve` (phiên user thật, từ chối token có `azp=agent-*` — A3) mới chuyển trạng thái.
- Từ chối → model nhận thông tin bị từ chối; **code** chặn đề xuất lại đúng món hoặc đơn đó tới hết câu trả lời, kể cả khi đổi số lượng. System prompt thêm câu "khi một hành động bị từ chối, không thử lại hành động đó" (khuyến nghị của [AI SDK](https://ai-sdk.dev/docs/agents/tool-approvals) 📘).
- Duyệt hết hạn sau 10 phút → `tool-output-denied`, không tự duyệt.

### 4.3 Giao thức stream
Đổi sang UI message stream của AI SDK ([stream protocol](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗): SSE, header `x-vercel-ai-ui-message-stream: v1`, kết thúc `data: [DONE]`. Ánh xạ:

| Hiện tại | Mới |
|---|---|
| `token` | `text-start` / `text-delta` / `text-end` |
| gọi tool | `tool-input-available` → `tool-output-available` |
| tool ghi chờ duyệt | `tool-approval-request {toolCallId, approvalId}`; bị từ chối/hết hạn → `tool-output-denied` |
| nội dung thẻ duyệt | `data-action` (`id` = mã hành động): `tool`, `status`, `preview`, `expires_at`, `mandate_id`, `error`; gửi lại cùng `id` thì thẻ đổi tại chỗ |
| thẻ sản phẩm | `data-products` (part `data-*` tùy chỉnh) |
| `blocked` | `error {errorText}` thân thiện |
| `done` | `finish {finishReason}` |
| nguồn chính sách | `source-document {sourceId, title}` |

- Một bước (`start-step` … `finish-step`) = một lời gọi model và kết quả tool của nó.
- `tool-output-available.output` chỉ có số lượng kết quả; nội dung thô không gửi ra trình duyệt.
- `data-products` lấy từ link `/p/<id>` trong câu trả lời, giá hỏi lại catalog lúc đó; ID model bịa ra thì không có thẻ.
- Lượt chạy ở luồng riêng: khách đóng trang giữa chừng thì câu trả lời vẫn được làm xong và lưu.
Đầu ra luôn ở dạng part cấu trúc; frontend không phân tích text để vẽ thẻ.

### 4.4 Danh tính, hội thoại, bộ nhớ
- `user_id` = `sub` từ token; không còn `customer_id` trong body.
- `conversations(id, user_id, persona, busy_until, retain_until, created_at)`, `messages(id, conversation_id, role, parts)`; chế độ **không** lưu ở đây mà hỏi identity đầu mỗi lượt (không hỏi được → chế độ 1); `thread_id` LangGraph = `conversation_id` (không phải user) → nhiều hội thoại, kiểm sở hữu mỗi request.
- Lưu ở Postgres `agent_db`, trạng thái đồ thị ở các bảng `checkpoint*` của LangGraph cùng DB. Redis chỉ còn đếm chi phí và tần suất.
- `retain_until` = 30 ngày nếu có đồng ý `agent_memory`, ngược lại 24 giờ. Không lưu hồ sơ sở thích riêng. `agent-worker` xóa hội thoại hết hạn mỗi 10 phút, gồm cả checkpoint.
- Mỗi hội thoại chạy một lượt một lúc; gửi chồng → 409 `CONVERSATION_BUSY`.
- Model thấy 10 lượt gần nhất; kết quả tool cũ hơn 3 lượt được bỏ khỏi prompt.

### 4.5 Phòng thủ (theo OWASP 2026, xem THREAT_MODEL_agent)
1. **Nội dung từ tool là dữ liệu:** bọc trong khối có nhãn, câu chỉ thị rõ ràng bị thay bằng `[đã lược]` (`guardrails.clean_external`; mẫu cố ý hẹp vì mẫu cũ xóa nhầm chữ trong review thật); mô tả sản phẩm, review là nguồn prompt injection gián tiếp chính.
2. **Hành động ghi** luôn qua duyệt hoặc mandate, kiểm ở server nghiệp vụ.
3. **JSON tool-call chặt:** đối số validate bằng Pydantic trước khi tạo `pending_action`; sai → yêu cầu model sửa một lần, sai tiếp → báo lỗi, không thực hiện. Model gọi y hệt một việc ghi hai lần trong cùng một bước thì chỉ làm một lần (`DUPLICATE_CALL`). Với model local, bật ép JSON theo schema của server suy luận (*cấu hình cụ thể kiểm khi làm*).
4. **Giới hạn:** tối đa 8 bước tool mỗi lượt, 3 tool ghi đang chờ duyệt mỗi hội thoại, ngân sách theo virtual key + theo user (llm-gateway).
5. Không có vị trí trả tiền; thứ tự kết quả đưa cho model giữ nguyên thứ hạng của search/recsys, không thêm tiêu chí thương mại.

### 4.6 API
| Endpoint | Ghi chú |
|---|---|
| `POST /v1/conversations` | Tạo hội thoại (`persona`) |
| `POST /v1/conversations/{id}/messages` | Trả stream (4.3) |
| `GET` / `DELETE /v1/conversations/{id}` | Lịch sử / xóa (chủ sở hữu, người khác nhận 404) |
| `POST /v1/agent-actions/{id}:approve` , `:reject` | Chỉ phiên user; trả stream tiếp tục, cùng `messageId`. Người khác nhận 404; đã quyết ngược lại → 409 `ACTION_ALREADY_DECIDED`; cờ ghi đang tắt → 503 `WRITE_TOOLS_DISABLED` |
| `POST /v1/feedback` | Thích/không thích câu trả lời → `agent.feedback.given.v1` |
Body gửi tin chỉ có `text`; field khác bị từ chối 400. Endpoint cũ `/chat/stream` **đã gỡ ngay ở PR 2.1**, không giữ sau cờ: nó sống nhờ dữ liệu Tiki, Qdrant và mã của `recsys` đã bỏ.

### 4.7 Event
`agent.action.proposed.v1` (lúc tạo pending action), `.approved.v1` / `.rejected.v1` (actor = user), `.executed.v1` (kết quả API, `order_id` nếu có). Payload: `action_id, conversation_id, tool, args_summary` (không chứa địa chỉ), `mode`, `mandate_id`; `proposed` thêm `user_connected`, `rejected` thêm `reason` (`USER`, `EXPIRED`, `SUPERSEDED`). Phát qua outbox, `agent-worker` gửi đi.

### 4.8 Tài liệu chính sách
`kb-docs/policies/*.md`, mỗi mục `##` là một đoạn, viết khớp với cách sàn mô phỏng đang chạy (hủy đơn, COD, giữ hàng 15 phút). Vector tính bằng `multilingual-e5-small` lúc khởi động và giữ trong bộ nhớ. Kế hoạch ban đầu là pgvector; chỉ có vài chục đoạn và tài liệu đi cùng image, nên một bảng riêng chỉ thêm việc đồng bộ.

## 5. ML/AI (lớp 3)
- Model qua gateway alias `chat-default`; persona = (system prompt phiên bản trong `prompt_registry`, bộ tool, client Keycloak).
- Eval trước khi đổi prompt/model: [agent-eval](agent-eval.md). Thí nghiệm online prompt/model qua experiment service (đơn vị: user).
- Router regex đã bỏ: model tự chọn tool, prompt bắt buộc tra chính sách trước khi trả lời.

### 5.1 Độ trễ đo được (25/12/2026, prompt v4, GPT-6 Luna, máy dev)
| Loại câu | Số lần gọi model | Tới chữ đầu tiên |
|---|---|---|
| Hỏi lại, từ chối | 1 | khoảng 1 s |
| Tìm hàng, đơn hàng, chính sách, gợi ý | 2 | p50 khoảng 2 s |
| So sánh theo tính năng chưa có trong kết quả tìm | 3 trở lên | 3–6 s |

- Trước v4, câu tìm hàng cần 3–6 lần gọi. Lý do chính là model tìm lại: `sort=price_asc` đưa phụ kiện rẻ lên đầu (tìm bàn phím ra dung dịch lau bàn phím). Tool nay không có `sort`, nhận nhiều cách gọi trong một lần, và trả kèm 4 tính năng đầu.
- Kết quả các cách gọi được trộn xen kẽ theo hạng và **không cắt bớt**; cắt thì thứ hạng quyết định món nào model được thấy.
- 92% lượt dưới 3 giây, SLO là 95% ([số đo](../operations/launches/slice-2.md)). Trong 382 lời gọi model, 82% có token đầu dưới 1 giây, khoảng 4% trên 2 giây, 1 lời gọi trên 10 giây.
- Chưa làm: gọi lại khi quá lâu chưa có token đầu; mức dịch vụ ưu tiên của nhà cung cấp (đắt hơn).

## 6. Vận hành (lớp 4)
- Metric: `agent_turns_total{outcome}`, `agent_first_text_seconds`, `agent_llm_cost_usd_total`, `agent_tool_calls_total{tool,status}`, `agent_actions_total` (tỉ lệ duyệt), `agent_action_decision_seconds` (từ đề xuất tới duyệt), chi phí/phiên, token đầu (SLO.md).
- Trace: mỗi lượt một span; span con cho mỗi tool, gắn `action_id`.
- Rollback: cờ `AGENT_WRITE_TOOLS_ENABLED=false` (mặc định) → chỉ còn tool đọc, thẻ đang chờ cũng không duyệt được. Bật ở môi trường thật khi bộ an toàn của agent-eval đạt.

## 7. Bảo mật và quyền riêng tư
Xử lý A1–A6, A8, A9 của THREAT_MODEL_agent; thêm A12 (giả mạo duyệt từ client) và A13 (IDOR bộ nhớ hội thoại — lỗi hiện có). Địa chỉ giao hàng không đi qua LLM: tool `checkout` dùng `address_id` mặc định của user, model chỉ thấy nhãn ("Nhà", "Công ty").

## 8. Phương án đã cân nhắc
- Chạy agent bằng AI SDK (TypeScript) trong BFF: được dùng sẵn `needsApproval`, nhưng mất code Python, RAG, eval hiện có. Giữ Python, chỉ nói đúng giao thức stream.
- `create_react_agent` dựng sẵn: code hiện tại cố ý tránh để giữ router tường minh — giữ nguyên lựa chọn đó.

## 9. Câu hỏi mở
- Chế độ 4 ở lát 2 chỉ hỗ trợ COD (không cần phương thức thanh toán lưu sẵn) — xem delegation-and-mandates mục 9.

## 10. Nguồn
[AI SDK — Stream protocol](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) 📗 · [AI SDK — Tool approvals](https://ai-sdk.dev/docs/agents/tool-approvals) 📘 · [LangGraph — Interrupts](https://docs.langchain.com/oss/langgraph/interrupts) 📘 · [Check Point — OWASP LLM Top 10 2026](https://blog.checkpoint.com/ai-security/reading-the-signals-in-the-owasp-llm-top-10-2026/) 📘 · Code: `agent_api/graph.py`, `tools.py`, `main.py`, `memory.py`, `guardrails.py`, `policy_engine.py`, `README.md`.
