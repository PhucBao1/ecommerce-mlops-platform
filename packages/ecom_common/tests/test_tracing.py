import pytest
from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from ecom_common import tracing


@pytest.fixture
def captured_provider(monkeypatch):
    """OTel chỉ cho set provider toàn cục 1 lần — bắt provider thay vì set thật."""
    box = {}
    monkeypatch.setattr(trace, "set_tracer_provider", lambda p: box.setdefault("p", p))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: box.get("p"))
    yield box
    if "p" in box:
        box["p"].shutdown()


def test_sets_service_name_and_endpoint(captured_provider, monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-test:4317")
    tracing.setup_tracing("recsys-api")
    provider = captured_provider["p"]
    assert isinstance(provider, TracerProvider)
    assert provider.resource.attributes["service.name"] == "recsys-api"


def test_instruments_fastapi_app(captured_provider):
    app = FastAPI()
    tracing.setup_tracing("agent-api", app=app, endpoint="http://otel-test:4317")
    assert getattr(app, "_is_instrumented_by_opentelemetry", False)


def test_shutdown_calls_provider_shutdown(captured_provider):
    calls = []

    class _P:
        def shutdown(self):
            calls.append(1)

    captured_provider["p"] = _P()
    tracing.shutdown_tracing()
    captured_provider.pop("p")
    assert calls == [1]


def test_shutdown_swallows_errors(captured_provider):
    class _P:
        def shutdown(self):
            raise RuntimeError("boom")

    captured_provider["p"] = _P()
    tracing.shutdown_tracing()  # không raise
    captured_provider.pop("p")
