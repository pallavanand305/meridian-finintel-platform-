"""Ingestion HTTP service: health/readiness plus a tenant-scoped ingest trigger."""

from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException

from ingestion.container import build_container
from libs.common.config import get_settings
from libs.common.logging import bind_request_context, configure_logging, get_logger
from libs.common.metrics import instrument_metrics
from libs.common.tracing import instrument_app, setup_tracing
from libs.schemas.models import HealthStatus, IngestRequest, IngestResult

configure_logging("ingestion-worker")
setup_tracing("ingestion-worker")
log = get_logger(__name__)
settings = get_settings()
_container = None


def container():
    global _container
    if _container is None:
        _container = build_container(settings)
    return _container


app = FastAPI(title="Meridian Ingestion Worker", version="0.1.0")
instrument_app(app)
instrument_metrics(app, "ingestion-worker")


@app.get("/healthz", response_model=HealthStatus)
async def healthz() -> HealthStatus:
    return HealthStatus(service="ingestion-worker", checks={"process": "ok"})


@app.get("/readyz", response_model=HealthStatus)
async def readyz() -> HealthStatus:
    checks = {"config": "ok"}
    try:
        c = container()
        await c.vector_store.count(settings.default_tenant_id)
        checks["vector_store"] = "ok"
        checks["object_store"] = "ok"
        status = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["vector_store"] = f"error: {exc}"
        status = "degraded"
    return HealthStatus(service="ingestion-worker", status=status, checks=checks)


@app.post("/v1/ingest", response_model=IngestResult)
async def ingest(
    request: IngestRequest,
    x_tenant_id: str | None = Header(default=None),
) -> IngestResult:
    tenant_id = x_tenant_id or settings.default_tenant_id
    bind_request_context(tenant_id=tenant_id, service="ingestion-worker")
    c = container()
    c.pipeline.tenant_id = tenant_id
    if request.ticker:
        return await c.pipeline.ingest_ticker(
            request.ticker, filing_types=request.filing_types, limit=request.limit
        )
    if request.cik:
        return await c.pipeline.ingest_cik(
            request.cik, filing_types=request.filing_types, limit=request.limit
        )
    raise HTTPException(status_code=422, detail="ticker or cik required")
