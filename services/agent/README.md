# agent-api — trợ lý mua sắm

FastAPI + LangGraph. Thiết kế: [agent-v2](../../docs/design/agent-v2.md). API: [agent-api.json](../../docs/reference/openapi/agent-api.json).

```
POST /v1/conversations/{id}/messages {text}
  → kiểm chủ hội thoại, tần suất, ngân sách; che PII; giành lượt (409 nếu đang bận)
  → model ↔ tool (tối đa 8 bước), LLM qua llm-gateway, API nghiệp vụ bằng token đổi từ token khách
  → stream theo AI SDK UI message stream v1, đồng thời lưu vào agent_db
```

| File | Việc |
|---|---|
| `routes.py`, `turn.py` | API hội thoại; chạy và lưu một lượt |
| `graph.py`, `llm.py` | Đồ thị LangGraph, model qua gateway |
| `tools.py`, `clients.py` | Tool, đổi token, gọi service |
| `policies.py` | Tra `kb-docs/policies/*.md` |
| `stream.py` | Giao thức AI SDK |
| `guardrails.py`, `cost_guard.py` | Che PII, lọc chỉ thị trong dữ liệu, tần suất, trần chi phí ngày |
| `prompt_registry.py`, `prompts/` | Phiên bản system prompt |

## Chạy
Cần profile `commerce`, llm-gateway có `OPENAI_API_KEY`, và `AGENT_DB_PASSWORD` trong env (volume Postgres cũ: `make db-init` để tạo `agent_db`).

```bash
make up PROFILES="commerce frontend agent" ENV_FILE=data/dev/local.env
```

Agent không mở cổng ra ngoài; storefront gọi qua BFF.

## Test
```bash
make test PKG=agent-api      # Postgres thật (Testcontainers), LLM và service giả
```

## Đổi prompt
Thêm `prompts/buyer_v5.txt`, chạy eval ([agent-eval](../../docs/design/agent-eval.md)), rồi:

```bash
docker exec agent-api python -m agent_api.prompt_registry set v5
```

Quay lại bản trước: `… prompt_registry rollback`. Có hiệu lực sau tối đa 30 giây.
