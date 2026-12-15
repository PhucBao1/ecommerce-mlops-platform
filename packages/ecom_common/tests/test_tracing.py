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


def test_setup_tracing_installs_trace_id_header(captured_provider):
    app = FastAPI()
    tracing.setup_tracing("identity", app=app, endpoint="http://otel-test:4317")
    assert any(m.cls is tracing.TraceIdHeaderMiddleware for m in app.user_middleware)


@pytest.fixture
def traced_client():
    """Provider riêng + exporter trong bộ nhớ (không gọi mạng), thứ tự middleware như setup_tracing."""
    from fastapi.testclient import TestClient
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    app = FastAPI()

    @app.get("/ping")
    def ping():
        return {"ok": True}

    app.add_middleware(tracing.TraceIdHeaderMiddleware)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    yield TestClient(app), exporter
    FastAPIInstrumentor.uninstrument_app(app)


def test_us_0_8_ac1_response_has_trace_id_of_server_span(traced_client):
    client, exporter = traced_client
    r = client.get("/ping")
    trace_id = r.headers["X-Trace-ID"]
    assert len(trace_id) == 32
    assert {format(s.context.trace_id, "032x") for s in exporter.get_finished_spans()} == {trace_id}


def test_us_0_8_ac1_continues_caller_trace_from_traceparent(traced_client):
    """BFF gửi traceparent → span của service nằm cùng trace, X-Trace-ID trả về đúng trace đó."""
    client, _ = traced_client
    caller_trace = "4bf92f3577b34da6a3ce929d0e0e4736"
    r = client.get("/ping", headers={"traceparent": f"00-{caller_trace}-00f067aa0ba902b7-01"})
    assert r.headers["X-Trace-ID"] == caller_trace


def test_no_header_without_span():
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.add_middleware(tracing.TraceIdHeaderMiddleware)

    @app.get("/ping")
    def ping():
        return {}

    assert "X-Trace-ID" not in TestClient(app).get("/ping").headers
