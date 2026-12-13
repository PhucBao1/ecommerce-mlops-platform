"""OpenTelemetry — gộp `agent_api/tracing.py::setup_tracing` và đoạn inline trong recsys_api."""

import logging

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from ecom_common.config import get_settings

logger = logging.getLogger(__name__)


def setup_tracing(service_name: str, app=None, endpoint: str | None = None) -> trace.Tracer:
    """Đặt TracerProvider toàn cục, export OTLP gRPC tới Jaeger.

    Truyền `app` (FastAPI) để tự tạo span cho mọi request.
    """
    endpoint = endpoint or get_settings().otel_exporter_otlp_endpoint
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
    )
    trace.set_tracer_provider(provider)
    if app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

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
