"""Trần chi phí LLM theo ngày: mỗi khách, và cả agent.

Rate limit chặn số tin nhắn chứ không chặn được một tin kéo theo nhiều vòng gọi tool. Trần theo tháng do
gateway giữ (llm-gateway 4.2). Redis hỏng thì cho qua, vì vẫn còn trần của gateway.
"""

import logging
from datetime import datetime, timezone

from ecom_common.problems import ProblemError
from ecom_common.redis_client import get_redis

from agent_api.metrics import COST, GUARDRAIL
from agent_api.settings import get_settings

logger = logging.getLogger(__name__)
KEY_TTL = 36 * 3600


def _keys(user_id: str) -> tuple[str, str]:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"agent:cost:{day}:user:{user_id}", f"agent:cost:{day}:all"


def check_budget(user_id: str) -> None:
    """Dựa trên tiền **đã** tiêu, nên lượt cuối có thể vượt trần một chút."""
    s = get_settings()
    try:
        mine, total = (float(v or 0) for v in get_redis(db=3, timeout=1).mget(_keys(user_id)))
    except Exception as exc:
        logger.warning("cost_guard_unavailable", extra={"error": type(exc).__name__})
        return
    if total >= s.global_daily_budget_usd:
        GUARDRAIL.labels("global_budget").inc()
        logger.error("global_budget_exceeded", extra={"spent": total})
        raise ProblemError(503, "ASSISTANT_BUSY", "Trợ lý đang quá tải, bạn thử lại sau nhé", headers={"Retry-After": "3600"})
    if mine >= s.user_daily_budget_usd:
        GUARDRAIL.labels("user_budget").inc()
        raise ProblemError(429, "DAILY_LIMIT", "Hôm nay bạn đã dùng hết lượt hỏi trợ lý, mai quay lại nhé")


def record_cost(user_id: str, usd: float) -> None:
    if usd <= 0:
        return
    COST.inc(usd)
    try:
        pipe = get_redis(db=3, timeout=1).pipeline()
        for key in _keys(user_id):
            pipe.incrbyfloat(key, usd)
            pipe.expire(key, KEY_TTL)
        pipe.execute()
    except Exception as exc:
        logger.warning("cost_record_failed", extra={"error": type(exc).__name__})
