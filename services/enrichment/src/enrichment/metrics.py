from prometheus_client import Counter, Gauge, Histogram

DECISIONS = Counter("enrichment_suggestions_total", "Gợi ý theo trạng thái cuối", ["status"])
CREATED = Counter("enrichment_values_total", "Giá trị LLM trả", ["result"])  # suggested | written | dropped
COST = Counter("enrichment_llm_cost_usd_total", "Chi phí LLM")
ERRORS = Counter("enrichment_llm_errors_total", "Lời gọi LLM hỏng", ["reason"])
SECONDS = Histogram("enrichment_extract_seconds", "Thời gian trích một sản phẩm", buckets=(1, 2, 3, 5, 8, 13, 20, 30))
WAITING = Gauge("enrichment_queue_oldest_seconds", "Sản phẩm người bán chờ gợi ý lâu nhất")
