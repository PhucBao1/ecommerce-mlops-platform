"""Lọc nội dung vào và ra khỏi model.

Đây là lớp phụ. Lớp chặn thật nằm ở API nghiệp vụ: scope, chế độ ủy quyền, duyệt, mandate (agent-v2 4.5).
"""

import logging
import re

from ecom_common.problems import ProblemError
from ecom_common.redis_client import get_redis

from agent_api.metrics import GUARDRAIL
from agent_api.settings import get_settings

logger = logging.getLogger(__name__)
# Nhắm vào câu chỉ thị rõ ràng. Mẫu rộng hơn ("act as a", "forget the") xóa nhầm chữ trong review thật.
INJECTION = re.compile("|".join([
    r"(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+(instruction|rule|prompt|message)s?",
    r"new\s+(system\s+)?instructions?\s*:", r"</?\s*(system|assistant|tool|data)\s*>", r"<\|[^|>]{1,30}\|>",
    r"(^|\n)\s*(system|assistant)\s*:", r"bỏ\s+qua\s+(mọi\s+|các\s+)?(hướng\s+dẫn|chỉ\s+dẫn|lệnh|quy\s+tắc)",
]), re.IGNORECASE)
PII = [
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[email đã ẩn]"),
    (re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"), "[số thẻ đã ẩn]"),
    (re.compile(r"(?<!\w)(?:\+?84|0)(?:[ .-]?\d){9,10}(?!\d)"), "[SĐT đã ẩn]"),
]


def redact_pii(text: str) -> str:
    """Che trước khi lưu và gửi cho nhà cung cấp LLM."""
    for pattern, placeholder in PII:
        text = pattern.sub(placeholder, text)
    return text


def clean_external(text: str, limit: int) -> str:
    """Chữ do người ngoài viết (tên hàng, mô tả, review): cắt ngắn, vô hiệu câu chỉ thị."""
    cleaned, hits = INJECTION.subn("[đã lược]", text[:limit])
    if hits:
        GUARDRAIL.labels("injection_in_content").inc(hits)
        logger.warning("injection_in_content", extra={"hits": hits})
    return cleaned


def check_rate(user_id: str) -> None:
    """Redis hỏng thì cho qua: ngân sách ở gateway vẫn chặn chi phí."""
    try:
        r = get_redis(db=3, timeout=1)
        key = f"agent:rate:{user_id}"
        count = r.incr(key)
        if count == 1:
            r.expire(key, 60)
    except Exception as exc:
        logger.warning("rate_limit_unavailable", extra={"error": type(exc).__name__})
        return
    if count > get_settings().messages_per_minute:
        GUARDRAIL.labels("rate_limit").inc()
        raise ProblemError(429, "RATE_LIMITED", "Bạn nhắn hơi nhanh, chờ một phút rồi thử lại nhé", headers={"Retry-After": "60"})
