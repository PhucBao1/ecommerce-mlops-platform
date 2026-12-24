"""Phiên bản system prompt: `prompts/buyer_<phiên bản>.txt`, bản đang dùng ghi ở Redis nên đổi không cần deploy.

    python -m agent_api.prompt_registry            # bản đang dùng và lịch sử
    python -m agent_api.prompt_registry set v2
    python -m agent_api.prompt_registry rollback
"""

import logging
import sys
import time
from pathlib import Path

from ecom_common.redis_client import get_redis

from agent_api.settings import get_settings

logger = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
ACTIVE, HISTORY = "agent:buyer:prompt:active", "agent:buyer:prompt:history"
CACHE_SECONDS = 30
_cache: tuple[float, str] | None = None


def _file(version: str) -> Path:
    return PROMPTS / f"buyer_{version}.txt"


def get_active() -> str:
    """Redis hỏng thì dùng bản biết gần nhất, chưa có thì bản mặc định."""
    global _cache
    if _cache and time.monotonic() - _cache[0] < CACHE_SECONDS:
        return _cache[1]
    fallback = _cache[1] if _cache else get_settings().agent_prompt_version
    try:
        version = get_redis(timeout=1).get(ACTIVE) or get_settings().agent_prompt_version
    except Exception as exc:
        logger.warning("prompt_registry_unavailable", extra={"error": type(exc).__name__})
        version = fallback
    if not _file(version).is_file():
        logger.error("prompt_version_missing", extra={"version": version})
        version = get_settings().agent_prompt_version
    _cache = (time.monotonic(), version)
    return version


def get_text(version: str) -> str:
    return _file(version).read_text(encoding="utf-8").strip()


def set_active(version: str) -> None:
    if not _file(version).is_file():
        raise SystemExit(f"Không có {_file(version).name}")
    r = get_redis()
    r.lpush(HISTORY, r.get(ACTIVE) or get_settings().agent_prompt_version)
    r.ltrim(HISTORY, 0, 9)
    r.set(ACTIVE, version)


def rollback() -> str:
    r = get_redis()
    if previous := r.lpop(HISTORY):
        r.set(ACTIVE, previous)
    return r.get(ACTIVE) or get_settings().agent_prompt_version


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["set", version]:
            set_active(version)
        case ["rollback"]:
            rollback()
    print("đang dùng:", get_active(), "· trước đó:", get_redis().lrange(HISTORY, 0, -1))
