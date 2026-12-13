"""Tạo Redis client từ cấu hình chung.

Quy ước db (P2-7): 0 = recommendation cache, 1 = Feast online store,
2 = agent memory, 3 = rate-limit / chống lạm dụng.
"""

import redis
import redis.asyncio

from ecom_common.config import get_settings


def _conn_kwargs(db: int, timeout: float | None, decode_responses: bool) -> dict:
    s = get_settings()
    kwargs = {
        "host": s.redis_host,
        "port": s.redis_port,
        "password": s.redis_password,
        "db": db,
        "decode_responses": decode_responses,
    }
    if timeout is not None:
        kwargs["socket_connect_timeout"] = timeout
        kwargs["socket_timeout"] = timeout
    return kwargs


def get_redis(
    db: int = 0, *, timeout: float | None = None, decode_responses: bool = True
) -> redis.Redis:
    """Client sync. `timeout` (giây) áp cho cả connect và từng lệnh; None = không giới hạn."""
    return redis.Redis(**_conn_kwargs(db, timeout, decode_responses))


def get_async_redis(
    db: int = 0, *, timeout: float | None = None, decode_responses: bool = True
) -> redis.asyncio.Redis:
    """Client async — dùng trong route `async def` để không chặn event loop."""
    return redis.asyncio.Redis(**_conn_kwargs(db, timeout, decode_responses))
