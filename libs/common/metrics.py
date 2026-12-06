"""Prometheus metrics shared by all HTTP services.

Exposes request count and latency histograms plus a /metrics endpoint. Kept
dependency-light so every service (FastAPI and Django) reports consistently.
"""

from __future__ import annotations

import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.requests import Request
from starlette.responses import Response

REQUESTS = Counter(
    "meridian_http_requests_total",
    "HTTP requests processed",
    ["service", "method", "path", "status"],
)
LATENCY = Histogram(
    "meridian_http_request_duration_seconds",
    "HTTP request latency",
    ["service", "method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
)
INSIGHTS = Counter(
    "meridian_insufficient_evidence_total",
    "Answers returned as insufficient evidence",
    ["service"],
)


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def instrument_metrics(app, service_name: str) -> None:
    @app.middleware("http")
    async def _metrics_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        elapsed = time.perf_counter() - started
        REQUESTS.labels(service_name, request.method, path, response.status_code).inc()
        LATENCY.labels(service_name, request.method, path).observe(elapsed)
        return response

    @app.get("/metrics", include_in_schema=False)
    async def _metrics() -> Response:
        return metrics_response()
