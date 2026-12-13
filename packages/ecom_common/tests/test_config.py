from ecom_common.config import get_settings


def test_defaults_match_old_getenv_defaults(monkeypatch):
    for var in ("REDIS_HOST", "REDIS_PORT", "REDIS_PASSWORD", "KAFKA_BOOTSTRAP_SERVERS",
                "OTEL_EXPORTER_OTLP_ENDPOINT", "LOG_LEVEL"):
        monkeypatch.delenv(var, raising=False)
    s = get_settings()
    assert s.redis_host == "redis"
    assert s.redis_port == 6379
    assert s.redis_password is None
    assert s.kafka_bootstrap_servers == "broker:29092"
    assert s.otel_exporter_otlp_endpoint == "http://jaeger:4317"
    assert s.log_level == "INFO"


def test_reads_env_on_every_call(monkeypatch):
    monkeypatch.setenv("REDIS_HOST", "redis-a")
    assert get_settings().redis_host == "redis-a"
    monkeypatch.setenv("REDIS_HOST", "redis-b")
    monkeypatch.setenv("REDIS_PORT", "6380")
    s = get_settings()
    assert (s.redis_host, s.redis_port) == ("redis-b", 6380)


def test_empty_redis_password_is_none(monkeypatch):
    monkeypatch.setenv("REDIS_PASSWORD", "")
    assert get_settings().redis_password is None
    monkeypatch.setenv("REDIS_PASSWORD", "secret")
    assert get_settings().redis_password == "secret"
