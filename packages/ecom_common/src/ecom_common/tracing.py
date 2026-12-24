"""OpenTelemetry — gộp `agent_api/tracing.py::setup_tracing` và đoạn inline trong recsys_api."""

import logging
import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from ecom_common.config import get_settings

logger = logging.getLogger(__name__)


class TraceIdHeaderMiddleware:
    """ASGI: thêm `X-Trace-ID` vào mọi phản hồi HTTP (API_GUIDELINES, US-0.8).

    Phải nằm **trong** middleware OTel để đọc được span server — `setup_tracing` thêm nó
    trước khi gọi `FastAPIInstrumentor`.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_trace_id(message):
            if message["type"] == "http.response.start":
                ctx = trace.get_current_span().get_span_context()
                if ctx.is_valid:
                    headers = list(message.get("headers", []))
                    headers.append((b"x-trace-id", format(ctx.trace_id, "032x").encode()))
                    message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_trace_id)


def setup_tracing(service_name: str, app=None, endpoint: str | None = None) -> trace.Tracer:
    """Đặt TracerProvider toàn cục, export OTLP gRPC tới Jaeger.

    Truyền `app` (FastAPI) để tự tạo span cho mọi request.
    """
    endpoint = endpoint or get_settings().otel_exporter_otlp_endpoint
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    # Biến chuẩn của OTel: "none" = vẫn có span và trace_id nhưng không gửi đi (test, CI)
    if os.getenv("OTEL_TRACES_EXPORTER", "otlp").lower() != "none":
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
        )
    trace.set_tracer_provider(provider)
    if app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        app.add_middleware(TraceIdHeaderMiddleware)
        FastAPIInstrumentor.instrument_app(app)
    logger.info("otel_tracing_configured", extra={"endpoint": endpoint})
    return trace.get_tracer(service_name)


def shutdown_tracing() -> None:
    """Flush span còn trong hàng đợi trước khi process tắt (gọi trong lifespan)."""
    try:
        provider = trace.get_tracer_provider()
        if hasattr(provider, "shutdown"):
            provider.shutdown()
        logger.info("otel_spans_flushed_on_shutdown")
    except Exception as exc:
        logger.warning("otel_shutdown_failed", extra={"error": str(exc)})
