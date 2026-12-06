"""OpenTelemetry setup that degrades gracefully when OTel is not installed.

Services call ``setup_tracing(service_name)`` and ``instrument_app(app)``. If the
OpenTelemetry SDK/exporter is unavailable (e.g. lightweight test env), calls are
no-ops rather than failures.
"""

from __future__ import annotations

from typing import Any

from libs.common.config import get_settings
from libs.common.logging import get_logger

log = get_logger(__name__)

try:  # pragma: no cover - exercised only when OTel is installed
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    _OTEL_AVAILABLE = True
except Exception:  # pragma: no cover
    _OTEL_AVAILABLE = False
    trace = None  # type: ignore[assignment]


def setup_tracing(service_name: str) -> None:
    settings = get_settings()
    if not settings.tracing_enabled:
        return
    if not _OTEL_AVAILABLE:
        log.warning("otel_unavailable", service=service_name)
        return
    resource = Resource.create(
        {"service.name": service_name, "service.namespace": settings.otel_service_namespace}
    )
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint, insecure=True)
        )
    )
    trace.set_tracer_provider(provider)


def instrument_app(app: Any) -> None:
    if not _OTEL_AVAILABLE:
        return
    try:  # pragma: no cover
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception:  # pragma: no cover
        log.warning("otel_fastapi_instrumentation_unavailable")


def current_trace_id() -> str | None:
    if not _OTEL_AVAILABLE:
        return None
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return None
