# ADR-0007: LLM gateway — LiteLLM Proxy

Trạng thái: **Proposed** · Ngày: 12/12/2026
Liên quan: ARCHITECTURE_V2 mục 9; `docs/operations/COST.md`

## Bối cảnh
- `agent_api/graph.py` tự chọn backend (Anthropic / vLLM / Ollama); `litellm` chỉ dùng tính chi phí; `cost_guard.py` tự viết giới hạn ngân sách.
- Kế hoạch: gọi API để thử, chuyển local khi có số đo → cần đổi model mà không sửa code; nhiều service sắp dùng LLM (agent 3 persona, enrichment, eval/judge).

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **LiteLLM Proxy** | Endpoint chung kiểu OpenAI; virtual key; ngân sách; fallback/retry/cooldown; log OTel/Prometheus; MIT; repo đã dùng thư viện litellm | Cần Postgres; một số tính năng thuộc gói Enterprise |
| Tự viết lớp mỏng | Kiểm soát hoàn toàn | Tự làm fallback, ngân sách, log |
| Giữ như hiện tại | Không tốn công | Mỗi service tự làm, khó đổi model |

## Kiểm chứng tính năng (đọc tài liệu chính thức)
| Tính năng cần | Trạng thái theo tài liệu |
|---|---|
| Fallback, retry, cooldown, timeout trong `config.yaml` | Có; trang không đánh dấu Enterprise ([reliability](https://docs.litellm.ai/docs/proxy/reliability)) |
| Ngân sách theo virtual key / user / team, `max_budget` + `budget_duration` | Có; không đánh dấu Enterprise ([budgets](https://docs.litellm.ai/docs/proxy/budgets)) |
| Ngân sách theo organization, project, **theo từng model** | **Enterprise** ([budgets](https://docs.litellm.ai/docs/proxy/budgets)) |
| Hành vi khi hết ngân sách | Từ chối trước khi gọi nhà cung cấp, mặc định HTTP 422 `budget_exceeded` |

## Quyết định (đề xuất)
Dùng **LiteLLM Proxy**, chỉ dùng tính năng không thuộc Enterprise:
- Virtual key theo service: `agent-buyer`, `agent-seller`, `data-agent`, `enrichment-jobs`, `eval`; ngân sách theo key (thay cho ngân sách theo model).
- Bí danh model: `chat-default`, `chat-cheap`, `judge`, `embed-default`; fallback `chat-default`: API → vLLM local → Ollama.
- Giữ semantic cache ở agent.

## Hệ quả
- Bỏ dần `cost_guard.py`; agent xử lý lỗi 422 từ gateway thành thông báo thân thiện.
- Ngân sách theo người dùng cuối (giới hạn mỗi người mua) vẫn làm ở agent/identity nếu không dùng tính năng "customer budget" của gateway — xác định trong design doc `llm-gateway`.
