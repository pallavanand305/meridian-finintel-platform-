"""API gateway (edge service).

Responsibilities: authenticate JWTs / API keys against the control plane,
enforce per-tenant rate limits and quotas, add request IDs, apply CORS and
input limits, and route to query-service / ingestion-worker.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse

from gateway.upstream import UpstreamClient
from libs.common.config import get_settings
from libs.common.logging import bind_request_context, configure_logging, get_logger
from libs.common.metrics import instrument_metrics
from libs.common.tracing import instrument_app, setup_tracing
from libs.security.rbac import Permission, has_permission
from libs.storage.factory import build_cache

configure_logging("api-gateway")
setup_tracing("api-gateway")
log = get_logger(__name__)
settings = get_settings()

MAX_BODY_BYTES = 1_000_000

_upstream: UpstreamClient | None = None
_cache: Any = None


def upstream() -> UpstreamClient:
    global _upstream
    if _upstream is None:
        _upstream = UpstreamClient(settings)
    return _upstream


def cache() -> Any:
    global _cache
    if _cache is None:
        _cache = build_cache(settings)
    return _cache


app = FastAPI(
    title="Meridian API Gateway",
    version="0.1.0",
    description="Edge auth, rate limiting and routing. Not investment advice.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.environment in {"local", "test"} else [],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "X-API-Key", "Content-Type", "X-Tenant-Id", "X-Request-Id"],
)
instrument_app(app)
instrument_metrics(app, "api-gateway")


@dataclass
class AuthContext:
    tenant_id: str
    role: str
    scopes: list[str]
    quota: int
    used: int
    remaining: int
    principal_id: str


@app.middleware("http")
async def edge_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse(
            status_code=413, content={"error": "payload_too_large", "request_id": request_id}
        )
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_gateway_error", error=str(exc), path=request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_error",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


async def authenticate(request: Request) -> AuthContext:
    authorization = request.headers.get("Authorization")
    api_key = request.headers.get("X-API-Key")
    if not authorization and not api_key:
        from fastapi import HTTPException

        raise HTTPException(status_code=401, detail="missing credentials")
    data = await upstream().verify(authorization, api_key)
    if not data:
        from fastapi import HTTPException

        raise HTTPException(status_code=401, detail="invalid credentials")
    ctx = AuthContext(
        tenant_id=data["tenant_id"],
        role=data.get("role", "viewer"),
        scopes=data.get("scopes", []),
        quota=int(data.get("quota", 0)),
        used=int(data.get("used", 0)),
        remaining=int(data.get("remaining", 0)),
        principal_id=data.get("principal_id", ""),
    )
    if ctx.remaining <= 0:
        from fastapi import HTTPException

        raise HTTPException(status_code=429, detail="monthly quota exceeded")
    bind_request_context(
        tenant_id=ctx.tenant_id, request_id=getattr(request.state, "request_id", None)
    )
    return ctx


async def rate_limit(request: Request, ctx: AuthContext = Depends(authenticate)) -> AuthContext:
    minute = int(time.time() // 60)
    key = f"gateway:rl:{ctx.tenant_id}:{minute}"
    count = await cache().incr(key, ttl_seconds=60)
    if count > settings.gateway_rate_limit_per_minute:
        from fastapi import HTTPException

        raise HTTPException(status_code=429, detail="rate limit exceeded")
    request.state.auth = ctx
    return ctx


def _forward_headers(request: Request, ctx: AuthContext) -> dict[str, str]:
    headers = {
        "X-Tenant-Id": ctx.tenant_id,
        "X-Request-Id": getattr(request.state, "request_id", ""),
        "X-User-Role": ctx.role,
    }
    if request.headers.get("accept"):
        headers["Accept"] = request.headers["accept"]
    return headers


def _relay(response) -> Response:
    content_type = response.headers.get("content-type", "application/json")
    return Response(
        content=response.content, status_code=response.status_code, media_type=content_type
    )


@app.get("/", include_in_schema=False)
async def root() -> dict[str, Any]:
    return {
        "service": "api-gateway",
        "version": "0.1.0",
        "disclaimer": settings.disclaimer,
        "endpoints": ["/v1/query", "/v1/query/stream", "/v1/companies", "/v1/ingest"],
    }


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"status": "ok", "service": "api-gateway", "version": "0.1.0"}


@app.get("/readyz")
async def readyz() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "api-gateway",
        "checks": {
            "control_plane": settings.control_plane_url,
            "query_service": settings.query_service_url,
        },
    }


@app.get("/v1/usage")
async def usage(request: Request, ctx: AuthContext = Depends(rate_limit)) -> dict[str, Any]:
    return {
        "tenant_id": ctx.tenant_id,
        "plan_quota": ctx.quota,
        "used": ctx.used,
        "remaining": ctx.remaining,
        "disclaimer": settings.disclaimer,
    }


@app.post("/v1/query")
async def query(request: Request, ctx: AuthContext = Depends(rate_limit)) -> Response:
    body = await request.json()
    response = await upstream().forward(
        "POST", "/v1/query", json=body, headers=_forward_headers(request, ctx)
    )
    if response.status_code == 200:
        await upstream().record_usage(ctx.tenant_id)
    return _relay(response)


@app.post("/v1/query/stream")
async def query_stream(request: Request, ctx: AuthContext = Depends(rate_limit)):
    body = await request.json()
    response = await upstream().stream(
        "POST", "/v1/query/stream", json=body, headers=_forward_headers(request, ctx)
    )
    if response.status_code == 200:
        await upstream().record_usage(ctx.tenant_id)

    async def relay():
        try:
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            await response.aclose()

    return StreamingResponse(
        relay(),
        status_code=response.status_code,
        media_type=response.headers.get("content-type", "text/event-stream"),
    )


@app.get("/v1/companies")
async def companies(request: Request, ctx: AuthContext = Depends(rate_limit)) -> Response:
    response = await upstream().forward(
        "GET", "/v1/companies", headers=_forward_headers(request, ctx)
    )
    return _relay(response)


@app.get("/v1/graph/{cik}")
async def graph(cik: str, request: Request, ctx: AuthContext = Depends(rate_limit)) -> Response:
    response = await upstream().forward(
        "GET", f"/v1/graph/{cik}", headers=_forward_headers(request, ctx)
    )
    return _relay(response)


@app.get("/v1/filings/{accession}")
async def filing(
    accession: str, request: Request, ctx: AuthContext = Depends(rate_limit)
) -> Response:
    response = await upstream().forward(
        "GET", f"/v1/filings/{accession}", headers=_forward_headers(request, ctx)
    )
    return _relay(response)


@app.post("/v1/feedback")
async def feedback(request: Request, ctx: AuthContext = Depends(rate_limit)) -> Response:
    body = await request.json()
    response = await upstream().forward(
        "POST", "/v1/feedback", json=body, headers=_forward_headers(request, ctx)
    )
    return _relay(response)


@app.post("/v1/ingest")
async def ingest(request: Request, ctx: AuthContext = Depends(rate_limit)) -> Response:
    if not has_permission(ctx.role, Permission.INGEST):
        return JSONResponse(status_code=403, content={"error": "ingest_not_permitted"})
    body = await request.json()
    response = await upstream().ingest(body, _forward_headers(request, ctx))
    return _relay(response)
