"""FastAPI query service.

Endpoints: /v1/query, /v1/query/stream (SSE), /v1/companies, /v1/filings/{id},
/v1/feedback, /healthz, /readyz. Every response carries the not-investment-advice
disclaimer; every answer is citation-verified or returns "insufficient evidence".
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from libs.common.config import get_settings
from libs.common.errors import MeridianError, RateLimitedError, UpstreamError
from libs.common.logging import bind_request_context, configure_logging, get_logger
from libs.common.metrics import instrument_metrics
from libs.common.tracing import instrument_app, setup_tracing
from libs.schemas.models import (
    AnswerWithCitations,
    FeedbackRecord,
    FeedbackRequest,
    HealthStatus,
    QueryRequest,
)
from queryservice.container import QueryContainer, build_container

configure_logging("query-service")
setup_tracing("query-service")
log = get_logger(__name__)
settings = get_settings()

_container: QueryContainer | None = None


def container() -> QueryContainer:
    global _container
    if _container is None:
        _container = build_container(settings)
    return _container


def reset_container() -> None:
    global _container
    _container = None


app = FastAPI(
    title="Meridian Query Service",
    version="0.1.0",
    description="Evidence-backed financial research. Not investment advice.",
)
instrument_app(app)
instrument_metrics(app, "query-service")


@app.exception_handler(MeridianError)
async def meridian_error_handler(_request, exc: MeridianError) -> JSONResponse:
    return JSONResponse(status_code=exc.http_status, content=exc.to_dict())


def get_tenant(
    x_tenant_id: str | None = Header(default=None), x_request_id: str | None = Header(default=None)
) -> str:
    tenant_id = x_tenant_id or settings.default_tenant_id
    bind_request_context(tenant_id=tenant_id, request_id=x_request_id)
    return tenant_id


async def enforce_rate_limit(tenant_id: str = Depends(get_tenant)) -> None:
    c = container()
    minute = int(time.time() // 60)
    count = await c.cache.incr(f"rl:{tenant_id}:{minute}", ttl_seconds=60)
    if count > settings.gateway_rate_limit_per_minute:
        raise RateLimitedError("per-tenant rate limit exceeded")


@app.get("/", include_in_schema=False)
async def root() -> dict[str, Any]:
    return {
        "service": "query-service",
        "version": "0.1.0",
        "disclaimer": settings.disclaimer,
    }


@app.get("/healthz", response_model=HealthStatus)
async def healthz() -> HealthStatus:
    return HealthStatus(service="query-service", checks={"process": "ok"})


@app.get("/readyz", response_model=HealthStatus)
async def readyz() -> HealthStatus:
    checks = {"config": "ok"}
    status = "ok"
    try:
        await container().vector_store.count(settings.default_tenant_id)
        checks["vector_store"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["vector_store"] = f"error: {exc}"
        status = "degraded"
    return HealthStatus(service="query-service", status=status, checks=checks)


@app.post("/v1/query", response_model=AnswerWithCitations)
async def query(
    request: QueryRequest,
    tenant_id: str = Depends(get_tenant),
    _: None = Depends(enforce_rate_limit),
) -> AnswerWithCitations:
    if len(request.question) > settings.max_question_chars:
        raise HTTPException(status_code=422, detail="question too long")
    try:
        return await asyncio.wait_for(
            container().answer_service.answer(
                tenant_id,
                request.question,
                filters=request.filters,
                top_k=request.top_k,
            ),
            timeout=settings.query_timeout_seconds,
        )
    except TimeoutError as exc:
        raise UpstreamError("query timed out") from exc


@app.post("/v1/query/stream")
async def query_stream(
    request: QueryRequest,
    tenant_id: str = Depends(get_tenant),
    _: None = Depends(enforce_rate_limit),
) -> StreamingResponse:
    answer = await asyncio.wait_for(
        container().answer_service.answer(
            tenant_id, request.question, filters=request.filters, top_k=request.top_k
        ),
        timeout=settings.query_timeout_seconds,
    )

    async def event_stream():
        yield f"event: start\ndata: {json.dumps({'request_id': answer.request_id})}\n\n"
        for token in answer.answer.split():
            yield f"event: token\ndata: {json.dumps({'token': token + ' '})}\n\n"
        yield f"event: done\ndata: {answer.model_dump_json()}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/v1/companies")
async def list_companies(tenant_id: str = Depends(get_tenant)) -> dict[str, Any]:
    companies = await container().vector_store.list_companies(tenant_id)
    return {
        "companies": companies,
        "count": len(companies),
        "disclaimer": settings.disclaimer,
    }


@app.get("/v1/graph/{cik}")
async def get_graph(cik: str, tenant_id: str = Depends(get_tenant)) -> dict[str, Any]:
    graph = await container().graph_store.get_company_graph(tenant_id, cik)
    if not graph.get("company") and not graph.get("nodes"):
        raise HTTPException(status_code=404, detail="graph not found")
    return {**graph, "disclaimer": settings.disclaimer}


@app.get("/v1/filings/{accession}")
async def get_filing(accession: str, tenant_id: str = Depends(get_tenant)) -> dict[str, Any]:
    filing = await container().vector_store.get_filing(tenant_id, accession)
    if filing is None:
        raise HTTPException(status_code=404, detail="filing not found")
    return {"filing": filing.model_dump(mode="json"), "disclaimer": settings.disclaimer}


@app.post("/v1/feedback")
async def submit_feedback(
    request: FeedbackRequest,
    tenant_id: str = Depends(get_tenant),
) -> dict[str, Any]:
    record = FeedbackRecord(
        request_id=request.request_id,
        tenant_id=tenant_id,
        rating=request.rating,
        reason=request.reason or request.comment,
    )
    await container().feedback.add(record)
    return {"status": "accepted", "disclaimer": settings.disclaimer}
