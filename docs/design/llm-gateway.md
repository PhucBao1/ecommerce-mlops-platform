# Design doc: llm-gateway

Trạng thái: Implemented trên máy dev (vLLM, Anthropic chưa gọi thật) · Ngày: 12/12/2026 · Lát cắt: 0 · Service: llm-gateway (LiteLLM Proxy)
Liên quan: [PRD lát 0](../product/prd/slice-0.md), [ADR-0007](../architecture/adr/0007-llm-gateway-litellm.md), [COST.md](../operations/COST.md), [EVAL_PLAN](../quality/EVAL_PLAN.md), [THREAT_MODEL_agent](../security/THREAT_MODEL_agent.md) (A7, A8)

## 1. Bối cảnh và phạm vi
Hiện trạng (`docker-compose.app.yml`, `agent_api/graph.py`, `cost_guard.py`):
- Agent tự chọn backend bằng `AGENT_LLM_BACKEND` (ollama / vllm / anthropic); mỗi backend một biến URL/model riêng.
- `nginx-vllm` cân tải 2 replica vLLM bằng IP gán cứng (phải sửa tay mỗi lần Terraform tạo lại replica).
- Giới hạn chi phí tự viết: `USER_DAILY_BUDGET_USD=0.50`, `GLOBAL_DAILY_BUDGET_USD=5.00`.
- Khóa `ANTHROPIC_API_KEY` nằm trong env của agent-api.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** mọi lời gọi LLM/embedding đi qua một cổng; đổi model bằng cấu hình; fallback API → vLLM → Ollama; ngân sách theo service; khóa nhà cung cấp chỉ ở gateway; bỏ nginx-vllm.
- **Không phải:** semantic cache ở gateway (agent đã có cache riêng); tính năng Enterprise (ngân sách theo model, theo organization).

## 3. Sản phẩm (lớp 1)
Người dùng không thấy gateway; họ thấy: agent không chết khi một nhà cung cấp lỗi, và nhận thông báo thân thiện khi hết ngân sách. Metric: tỉ lệ lời gọi phải fallback, chi phí mỗi phiên agent.

## 4. Kỹ thuật (lớp 2)

### 4.1 Cấu hình `deploy/llm-gateway/config.yaml`
**Đang dùng (lát 2):** `config.openai.yaml` — `chat-default`, `chat-cheap`, `judge` đều là `openai/gpt-6-luna`, không fallback. Chủ dự án chọn chỉ dùng model này. Giá 0,10 USD vào / 0,50 USD ra mỗi 1 triệu token ([OpenAI](https://developers.openai.com/api/docs/models/gpt-6-luna.md) 📗).
- Chat Completions của OpenAI chỉ cho Luna gọi tool khi `reasoning_effort=none` ([OpenAI](https://developers.openai.com/api/docs/models/gpt-6-luna.md) 📗) → ba alias trên đặt `none`.
- `chat-reasoning`: cùng model, `reasoning_effort=low`, LiteLLM chuyển sang Responses API bằng tiền tố `openai/responses/`. Đặt `store: false` vì mặc định OpenAI giữ nội dung 30 ngày. Chỉ key `eval` được gọi.

**Đã cài (lát 0):** hai file khác, chọn bằng `LLM_GATEWAY_CONFIG`:
- `config.yaml` (mặc định khi không đặt biến, local — chưa có EC2/GPU): `chat-default`, `chat-cheap`, `judge` đều trỏ `ollama_chat/qwen2.5:3b`.
- `config.aws.yaml`: `chat-default` = Anthropic (`order: 1`) → 2 replica vLLM (`order: 2`, `VLLM_A_URL`/`VLLM_B_URL`) → fallback `chat-local` (Ollama); `judge` = Anthropic, không fallback.
- Image `ghcr.io/berriai/litellm-database:v1.110.4`; `STORE_MODEL_IN_DB=False` (model chỉ khai trong file).

Bản thiết kế ban đầu:
```yaml
model_list:
  # chat-default: API trước, vLLM sau (order), cùng một nhóm model
  - model_name: chat-default
    litellm_params: {model: anthropic/<model-api>, api_key: os.environ/ANTHROPIC_API_KEY, order: 1}
  - model_name: chat-default
    litellm_params: {model: hosted_vllm/Qwen/Qwen2.5-7B-Instruct-AWQ, api_base: os.environ/VLLM_A, order: 2}
  - model_name: chat-default
    litellm_params: {model: hosted_vllm/Qwen/Qwen2.5-7B-Instruct-AWQ, api_base: os.environ/VLLM_B, order: 2}
  - model_name: chat-local
    litellm_params: {model: ollama/qwen2.5:3b, api_base: http://ollama:11434}
  - model_name: chat-cheap   # user mô phỏng, phân loại ý định
    litellm_params: {model: ollama/qwen2.5:3b, api_base: http://ollama:11434}
  - model_name: judge
    litellm_params: {model: anthropic/<model-api>, api_key: os.environ/ANTHROPIC_API_KEY}
  - model_name: embed-default
    litellm_params: {model: <embedding tương thích OpenAI hoặc huggingface>, api_base: ...}
router_settings:
  routing_strategy: simple-shuffle
  num_retries: 2
  allowed_fails: 3
  cooldown_time: 60
litellm_settings:
  fallbacks: [{chat-default: [chat-local]}]
  request_timeout: 60
general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
  database_url: os.environ/LITELLM_DATABASE_URL   # litellm_db (ADR-0008)
```
Cách thứ tự hoạt động, theo [LiteLLM — Load balancing](https://docs.litellm.ai/docs/proxy/load_balancing) 📗:
- Các deployment cùng `model_name` tạo thành một nhóm, router tự cân tải trong nhóm. Chiến lược mặc định `simple-shuffle` phân phối ngẫu nhiên.
- `order` thấp được thử trước. Khi deployment `order=1` lỗi (lỗi kết nối, 404, 429), router chuyển sang `order=2`; mỗi mức có lượt retry riêng; hết mức mới tới `fallbacks` ở cấp model.
- Lỗi 429 đưa deployment vào cooldown ngay.
- Redis chỉ cần khi chạy nhiều instance proxy để dùng chung bộ đếm rpm/tpm → lát 0 chạy **một** instance, không cần Redis cho gateway.

→ Hai replica vLLM là hai deployment cùng nhóm: **thay được nginx-vllm**. Địa chỉ replica lấy từ biến môi trường do Terraform output ghi vào, thay vì sửa file nginx.

Thứ tự (API trước, local sau) phản ánh chính sách hiện tại "gọi API để thử, chuyển local sau". Khi eval cho thấy local đạt ngưỡng (COST mục 4), chỉ cần đổi `order`.

### 4.2 Virtual key và ngân sách
Theo ADR-0007 và COST.md: mỗi service một virtual key (`agent-buyer`, `agent-seller`, `data-agent`, `enrichment-jobs`, `eval`) với `max_budget` + `budget_duration`. Key tạo bằng script `deploy/llm-gateway/bootstrap_keys.py` (gọi `/key/generate` bằng master key) và ghi vào `.env` của từng service.

**Đã cài:** giá trị key nằm trong `.env` (`LITELLM_KEY_AGENT_BUYER`, `LITELLM_KEY_EVAL`, bắt đầu `sk-`); container một lần `llm-gateway-init` chạy `bootstrap_keys.py` (chỉ thư viện chuẩn) để tạo hoặc cập nhật key với `max_budget` (`LLM_BUDGET_*_USD`), `budget_duration` (`LLM_BUDGET_DURATION`, mặc định 1 tháng theo COST.md; trước lát 2 biến này không được truyền vào container nên luôn là 1 ngày) và danh sách alias được gọi (`agent-buyer` gọi `judge` → 403). Chạy lại an toàn.

**Ngân sách mỗi người dùng** (thay `USER_DAILY_BUDGET_USD`): agent gửi trường `user` = `sub` của JWT (định danh giả) cùng request.
- **Kết quả kiểm (v1.110.4):** `litellm_settings.max_end_user_budget` **không chặn** — end-user chỉ được ghi chi tiêu (theo lô ~60 s, xem `/customer/info`), không bị từ chối dù vượt. Ngân sách theo key thì chặn đúng: HTTP 422, `type: budget_exceeded`, thông điệp `Budget has been exceeded! Key=...`.
- **Vì vậy giữ `cost_guard.py` cho phần theo user**: LiteLLM gắn `usage.cost` (giá theo model thật đã phục vụ, kể cả sau fallback) vào chunk usage cuối của stream; agent đọc trường này (`_GatewayChatModel`) rồi `record_cost` như trước. Ngân sách toàn cục = ngân sách key ở gateway.

### 4.3 Thay đổi ở agent
**Đã cài:** `LLM_GATEWAY_URL`, `LLM_GATEWAY_KEY`, `AGENT_LLM_MODEL`; compose của agent-api không còn `ANTHROPIC_API_KEY`, `AGENT_LLM_BACKEND`, `OLLAMA_URL`, `VLLM_URL` (US-0.6 AC4). Câu "đang bận" do `agent_node` tự trả trước đây không tới được client (chỉ token stream mới được gửi) — `run_graph_stream` nay gửi cả câu trả lời node `agent` tự tạo, áp dụng luôn cho fallback khi LLM lỗi.

- Mọi backend LangChain → một client tương thích OpenAI: `base_url=http://llm-gateway:4000`, `api_key=<virtual key>`, `model=chat-default`.
- Bỏ biến `AGENT_LLM_BACKEND`, `VLLM_URL`, `OLLAMA_URL`, `ANTHROPIC_API_KEY` khỏi agent-api.
- Xử lý lỗi hết ngân sách (theo ADR-0007, gateway từ chối trước khi gọi nhà cung cấp, mặc định HTTP 422 `budget_exceeded`) → agent trả câu "đang bận, thử lại sau" và log metric `llm_budget_exceeded_total`.
- Embedding RAG (`dangvantuan/vietnamese-embedding` đang chạy trong process agent): **giữ nguyên ở lát 0** — chuyển qua `embed-default` chỉ khi có phục vụ embedding riêng (quyết định ở `agent-v2`).

### 4.3a Thay đổi ở eval
**Đã cài:** `ml/agent_eval/src/agent_eval/gateway.py` dựng client tương thích OpenAI tới `LLM_GATEWAY_URL` (mặc định `http://llm-gateway:4000`) bằng key `LITELLM_KEY_EVAL`, alias `judge` (`EVAL_JUDGE_ALIAS`). Hai script DeepEval và RAGAS dùng chung client này đã gỡ ở PR 2.1 của lát 2, viết lại ở PR 5.1; `ml/agent_eval` không còn đọc `ANTHROPIC_API_KEY`, `AGENT_LLM_BACKEND`, `OLLAMA_URL`, `VLLM_URL`.
- Chạy từ host qua `http://llm.localhost`: Traefik basicauth chiếm header `Authorization`, nên đặt `LLM_GATEWAY_BASIC_AUTH=user:pass` và key đi bằng header `x-litellm-api-key` (đã kiểm trên v1.110.4: `Authorization: Basic …` + `x-litellm-api-key` → 200). Cách này chỉ đủ cho RAGAS; DeepEval chạy cả graph agent (client agent dùng `Authorization: Bearer`) nên chạy trong mạng compose.
- DeepEval đặt `LLM_GATEWAY_KEY` = key `eval` nếu chưa set, để chi phí của agent được chấm tính vào key `eval` chứ không vào `agent-buyer`.
- Model thật: body response chỉ trả alias; lấy từ header `x-litellm-model-name` qua event hook của httpx (`GatewayUsage`), log MLflow `judge_alias`, `judge_model`, `judge_responses`, `judge_fallbacks` (cùng `agent_alias` ở DeepEval). `judge_fallbacks > 0` hoặc nhiều model trong `judge_model` nghĩa là số đo bị lẫn.
- DeepEval luôn gửi `response_format` (`json_schema` khi có schema, ngược lại `json_object`); LiteLLM dịch sang dạng của từng provider. Test chỉ dùng mock transport; judge thật qua Ollama và Anthropic: kiểm khi làm (lần chạy eval đầu tiên).

### 4.4 Quan sát
- Bật callback Prometheus/OTel của LiteLLM; dashboard: chi phí theo key, tỉ lệ fallback, độ trễ theo deployment. **Đã kiểm:** `callbacks: ["prometheus"]` chạy ở bản miễn phí v1.110.4 (`litellm_proxy_total_requests_metric_total`, `litellm_request_total_latency_metric_*`… gắn nhãn key alias, model group, deployment). `/metrics/` mặc định đòi key → đặt `require_auth_for_metrics_endpoint: false` (gateway không publish cổng); Prometheus job `llm-gateway`. Dashboard Grafana: chưa làm.
- Tắt lưu nội dung prompt/response, chỉ giữ metadata (DATA_PRIVACY mục 4).

### 4.5 Kết quả kiểm chứng (13–14/12/2026, LiteLLM v1.110.4 chạy thật)
| Ca | Cách kiểm | Kết quả |
|---|---|---|
| US-0.6 AC1 — đổi `order` | 2 deployment `mock_response` trong cùng `chat-default`, đổi `order`, restart | Luôn trả deployment `order` thấp nhất (5/5 lần) |
| US-0.6 AC2 — 429 | Deployment `order: 1` trả `litellm.RateLimitError` | Router chuyển sang `order: 2`, client nhận 200 |
| US-0.6 AC3 — hết ngân sách | Key `max_budget` rất nhỏ | Lời gọi thứ hai: 422 `budget_exceeded`; agent trả "Hệ thống đang bận…", `llm_budget_exceeded_total` +1 |
| US-0.6 AC4 | Compose agent-api | Không còn `ANTHROPIC_API_KEY`; khóa chỉ ở `llm-gateway` |
| Tool calling qua gateway | Graph thật của agent → gateway → Ollama (`qwen2.5:0.5b`) | Model gọi `search_products`, stream token bình thường |
| Chi phí | Deployment tính phí (mock) | `usage.cost` tới agent và vào `cost_guard` |
| Phân quyền key | Key `agent-buyer` gọi `judge`; key sai | 403; 401 |

**GPT-6 Luna (24/12/2026)** — `python -m agent_eval.tool_probe chat-default chat-reasoning --runs 5`: 10 kịch bản gọi tool, kết quả tool giả, mỗi kịch bản 5 lần, qua gateway thật.

| Alias | Đúng | Một lời gọi (trung vị / p95) | Khách thấy chữ đầu tiên (trung vị / p95) | Dưới 3 s | Chi phí |
|---|---|---|---|---|---|
| `chat-default` (không suy luận) | 50/50 | 0,86 / 1,31 s | 2,68 / 3,34 s | 41/50 | 0,0089 USD |
| `chat-reasoning` (`low`) | 50/50 | 0,61 / 1,31 s | 1,74 / 2,87 s | 48/50 | 0,0071 USD |

- Hai cách đúng ngang nhau nên giữ `chat-default` cho agent, theo tiêu chí đặt trước (chỉ đổi khi đúng hơn rõ rệt). `chat-reasoning` nhanh hơn trong lần đo này; so lại trên agent thật ở agent-eval, vì chữ đầu tiên đang sát SLO 3 s.
- Kịch bản dễ và ít tool hơn agent thật: kết quả chỉ cho biết model và gateway gọi tool được, không thay cho pass^k.
- Chưa lần nào trúng prompt cache (prompt thử trung bình vài trăm token). Đo lại với prompt thật của agent.

Chưa kiểm: Anthropic và vLLM thật (chưa có khóa API, chưa có GPU/EC2) — cấu hình `config.aws.yaml` mới chỉ được LiteLLM nạp, chưa gọi thật.

## 5. ML/AI (lớp 3)
- Alias giúp eval so sánh model chỉ bằng cách đổi `model_name` (EVAL_PLAN mục 1): log alias + model thật vào MLflow.
- Rủi ro: fallback sang model khác ngầm làm kết quả eval lẫn lộn → eval gọi deployment cụ thể (nhóm không có fallback). **Đã cài:** `judge` không nằm trong `fallbacks` nào của `config.yaml`/`config.aws.yaml` (test `ml/agent_eval/tests/test_gateway.py` giữ điều này), và eval log `judge_fallbacks` từ header `x-litellm-attempted-fallbacks`.

## 6. Vận hành (lớp 4)
- Container `llm-gateway` (profile `core`), `litellm_db` trên Postgres app; `llm-gateway-init` chạy một lần đăng ký key. UI `http://llm.localhost/ui` (basicauth Traefik + master key). Đo: healthy vài giây sau khi Postgres sẵn sàng, RAM ~760 MiB. `nginx-vllm` và `deploy/nginx/vllm.conf` đã xoá.
- Runbook RB-04 (vượt ngân sách), RB-06 (GPU spot bị thu hồi) cập nhật: không còn sửa nginx; kiểm cooldown trên UI LiteLLM.
- Rollback: giữ code backend cũ sau một cờ `LLM_VIA_GATEWAY=false` trong lát 0, xóa ở lát 1.

## 7. Bảo mật và quyền riêng tư
- Khóa nhà cung cấp chỉ nằm ở gateway (A7). Service chỉ có virtual key có ngân sách.
- Gateway không publish cổng; UI admin qua Traefik có xác thực.
- Không gửi địa chỉ/SĐT vào prompt (DATA_PRIVACY).

## 8. Phương án đã cân nhắc
- Giữ nginx-vllm + thêm LiteLLM phía trước: loại, hai lớp cân tải cho cùng việc.
- Fallback viết trong agent (LangChain `with_fallbacks`): loại, mỗi service phải tự làm lại.

## 9. Câu hỏi mở
- `embed-default` chưa khai trong config (embedding RAG vẫn chạy trong process agent, mục 4.3).
- `judge` và agent cùng là GPT-6 Luna nên điểm chấm câu trả lời có thể thiên vị: phải so với nhãn chấm tay trước khi dùng (EVAL_PLAN mục 1).

## 10. Nguồn
[LiteLLM — Proxy load balancing](https://docs.litellm.ai/docs/proxy/load_balancing) 📗 · [LiteLLM — Reliability](https://docs.litellm.ai/docs/proxy/reliability) 📘 · [LiteLLM — Budgets](https://docs.litellm.ai/docs/proxy/budgets) 📘 · Code: `docker-compose.app.yml`, `nginx/vllm.conf`, `agent_api/graph.py`, `cost_guard.py`.
