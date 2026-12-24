"""Cache Redis cho chi tiết sản phẩm (design doc mục 6). Redis lỗi thì đọc thẳng DB."""

import logging
from functools import lru_cache

import redis
from ecom_common.redis_client import get_redis

from catalog.settings import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client() -> redis.Redis:
    return get_redis(db=0, timeout=0.2)


def _key(product_id: str) -> str:
    return f"catalog:product:{product_id}"


def get(product_id: str) -> str | None:
    try:
        return _client().get(_key(product_id))
    except redis.RedisError as exc:
        logger.warning("catalog_cache_unavailable", extra={"error": type(exc).__name__})
        return None


def put(product_id: str, body: str) -> None:
    try:
        _client().set(_key(product_id), body, ex=get_settings().product_cache_ttl)
    except redis.RedisError:
        pass


def drop(product_ids: list[str]) -> None:
    """Gọi **sau** commit. Lỗi thì bản cũ tự hết hạn sau TTL."""
    try:
        for i in range(0, len(product_ids), 500):
            _client().delete(*map(_key, product_ids[i:i + 500]))
    except redis.RedisError as exc:
        logger.warning("catalog_cache_drop_failed", extra={"error": type(exc).__name__})
