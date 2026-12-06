"""Prometheus metrics for the Django control plane."""

from __future__ import annotations

import time

from django.http import HttpRequest, HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from libs.common.metrics import LATENCY, REQUESTS


class MetricsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        started = time.perf_counter()
        response = self.get_response(request)
        elapsed = time.perf_counter() - started
        REQUESTS.labels("control-plane", request.method, request.path, response.status_code).inc()
        LATENCY.labels("control-plane", request.method, request.path).observe(elapsed)
        return response


def metrics_view(_request: HttpRequest) -> HttpResponse:
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
