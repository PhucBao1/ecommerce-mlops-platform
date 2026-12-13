import redis
import redis.asyncio

from ecom_common.redis_client import get_async_redis, get_redis


def _kw(client) -> dict:
    return client.connection_pool.connection_kwargs


def test_sync_client_uses_settings(monkeypatch):
    monkeypatch.setenv("REDIS_HOST", "redis-x")
    monkeypatch.setenv("REDIS_PORT", "6390")
    monkeypatch.setenv("REDIS_PASSWORD", "pw")
    client = get_redis(db=3)
    assert isinstance(client, redis.Redis)
    kw = _kw(client)
    assert (kw["host"], kw["port"], kw["password"], kw["db"]) == ("redis-x", 6390, "pw", 3)
    assert kw["decode_responses"] is True
    # timeout=None giữ mặc định của redis-py, như code cũ không truyền timeout
    assert kw.get("socket_timeout") == _kw(redis.Redis()).get("socket_timeout")


def test_async_client_with_timeout(monkeypatch):
    monkeypatch.setenv("REDIS_PASSWORD", "")
    client = get_async_redis(db=0, timeout=1)
    assert isinstance(client, redis.asyncio.Redis)
    kw = _kw(client)
    assert kw["password"] is None
    assert kw["socket_timeout"] == 1
    assert kw["socket_connect_timeout"] == 1
