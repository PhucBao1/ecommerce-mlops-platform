from prometheus_client import Counter, Histogram

TURNS = Counter("agent_turns_total", "Lượt trả lời theo kết quả", ["outcome"])
TOOL_CALLS = Counter("agent_tool_calls_total", "Lời gọi tool", ["tool", "status"])
FIRST_TEXT = Histogram("agent_first_text_seconds", "Từ lúc nhận tin tới chữ đầu tiên (SLO < 3 s)",
                       buckets=(0.5, 1, 1.5, 2, 2.5, 3, 4, 6, 10, 30))
ACTIONS = Counter("agent_actions_total", "Hành động ghi theo trạng thái đi qua", ["tool", "status"])
DECISION_SECONDS = Histogram("agent_action_decision_seconds", "Từ lúc đề xuất tới lúc khách bấm",
                             buckets=(2, 5, 10, 30, 60, 120, 300, 600))
TURN_SECONDS = Histogram("agent_turn_seconds", "Thời gian cả lượt", buckets=(1, 2, 3, 5, 8, 13, 21, 34, 60))
TOKENS = Counter("agent_llm_tokens_total", "Token theo loại", ["kind"])
COST = Counter("agent_llm_cost_usd_total", "Chi phí LLM do gateway tính")
GUARDRAIL = Counter("agent_guardrail_total", "Nội dung bị chặn hoặc đánh dấu", ["reason"])
