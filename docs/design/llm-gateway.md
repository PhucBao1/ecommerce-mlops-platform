# Design doc: llm-gateway

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 0 · Service: llm-gateway (LiteLLM Proxy)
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

**Ngân sách mỗi người dùng** (thay `USER_DAILY_BUDGET_USD`): agent gửi trường `user` = `user_id` (định danh giả) cùng request; giới hạn theo end-user cấu hình ở gateway. Đã kiểm tài liệu LiteLLM (13/12/2026):
- Ngân sách mặc định: tạo budget bằng `POST /budget/new` (`max_budget`, …) rồi đặt `litellm_settings.max_end_user_budget_id: <budget_id>`; áp cả cho user chưa có trong DB. `max_end_user_budget` (số tiền) **không được thực thi** — đừng dùng.
- Trường `user` trong body là customer id (header `x-litellm-end-user-id` được ưu tiên hơn). Agent đặt `user` từ token, không lấy từ client.
- Vượt ngân sách: mặc định **HTTP 422**, `error.type = "budget_exceeded"` (đổi được bằng `budget_exceeded_status_code`) — khớp 4.3.
- **Chưa chắc phần reset theo ngày:** tài liệu không cho ví dụ `budget_duration` cho budget mặc định, và có issue báo `max_end_user_budget_id` không reset (so với tổng chi tích lũy, v1.81.12). → **Giữ `cost_guard.py` cho phần theo user** tới khi thử thật (budget `1d`, chờ qua mốc reset) cho thấy reset đúng; chỉ bỏ phần ngân sách toàn cục (gateway lo).
- Không bật `validate_end_user_id_in_db` (id lạ bị bỏ qua lặng lẽ → mất giới hạn).

### 4.3 Thay đổi ở agent
- Mọi backend LangChain → một client tương thích OpenAI: `base_url=http://llm-gateway:4000`, `api_key=<virtual key>`, `model=chat-default`.
- Bỏ biến `AGENT_LLM_BACKEND`, `VLLM_URL`, `OLLAMA_URL`, `ANTHROPIC_API_KEY` khỏi agent-api.
- Xử lý lỗi hết ngân sách (theo ADR-0007, gateway từ chối trước khi gọi nhà cung cấp, mặc định HTTP 422 `budget_exceeded`) → agent trả câu "đang bận, thử lại sau" và log metric `llm_budget_exceeded_total`.
- Embedding RAG (`dangvantuan/vietnamese-embedding` đang chạy trong process agent): **giữ nguyên ở lát 0** — chuyển qua `embed-default` chỉ khi có phục vụ embedding riêng (quyết định ở `agent-v2`).

### 4.4 Quan sát
- `litellm_settings.callbacks: ["prometheus", "otel"]`. Metric ở `/metrics` (từ v1.85 cần key; Prometheus scrape bằng key riêng, hoặc cổng `--prometheus_metrics_port`). OTel đọc `OTEL_EXPORTER_OTLP_ENDPOINT`/`OTEL_EXPORTER_OTLP_PROTOCOL=grpc` (cần `litellm[grpc]`), `OTEL_SERVICE_NAME=llm-gateway`.
- Dashboard: chi phí theo key `litellm_spend_metric`; fallback `litellm_deployment_successful_fallbacks` / `litellm_deployment_failed_fallbacks`; độ trễ theo deployment `litellm_llm_api_latency_metric` (nhãn `model_id`); lỗi `litellm_proxy_failed_requests_metric`.
- Tắt lưu nội dung prompt/response, chỉ giữ metadata: `litellm_settings.turn_off_message_logging: true` (DATA_PRIVACY mục 4).

## 5. ML/AI (lớp 3)
- Alias giúp eval so sánh model chỉ bằng cách đổi `model_name` (EVAL_PLAN mục 1): log alias + model thật vào MLflow.
- Rủi ro: fallback sang model khác ngầm làm kết quả eval lẫn lộn → eval gọi deployment cụ thể (nhóm không có fallback).

## 6. Vận hành (lớp 4)
- Container `llm-gateway` (profile `core`), `litellm_db` trên Postgres app.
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
- Model API cụ thể cho `chat-default` và `judge`: chọn khi chạy eval đầu tiên, dựa trên giá tại thời điểm đó.

## 10. Nguồn
[LiteLLM — Proxy load balancing](https://docs.litellm.ai/docs/proxy/load_balancing) 📗 · [LiteLLM — Reliability](https://docs.litellm.ai/docs/proxy/reliability) 📘 · [LiteLLM — Budgets](https://docs.litellm.ai/docs/proxy/budgets) 📗 · [LiteLLM — Legacy end users](https://docs.litellm.ai/docs/proxy/legacy_end_users) 📗 · [LiteLLM — Budget exceeded errors](https://docs.litellm.ai/docs/proxy/budget_exceeded_errors) 📗 · [LiteLLM — Prometheus](https://docs.litellm.ai/docs/proxy/prometheus) 📘 · [LiteLLM — OpenTelemetry](https://docs.litellm.ai/docs/observability/opentelemetry_integration) 📗 · [LiteLLM issue #24675](https://github.com/BerriAI/litellm/issues/24675) 📘 · Code: `docker-compose.app.yml`, `nginx/vllm.conf`, `agent_api/graph.py`, `cost_guard.py`.
