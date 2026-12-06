"""Graph-builder service: health endpoints and a background queue consumer."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException

from graphbuilder.container import GraphContainer, build_container
from libs.common.config import get_settings
from libs.common.logging import configure_logging, get_logger
from libs.common.metrics import instrument_metrics
from libs.common.tracing import instrument_app, setup_tracing

configure_logging("graph-builder")
setup_tracing("graph-builder")
log = get_logger(__name__)
settings = get_settings()
_container: GraphContainer | None = None


def container() -> GraphContainer:
    global _container
    if _container is None:
        _container = build_container(settings)
    return _container


async def _consume_loop(app: FastAPI) -> None:
    c = container()
    while True:
        try:
            processed = await c.queue.consume_once(c.builder.handle_event)
            if not processed:
                await asyncio.sleep(1.0)
        except asyncio.CancelledError:  # pragma: no cover
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("graph_consumer_error", error=str(exc))
            await asyncio.sleep(2.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if settings.environment != "test":
        task = asyncio.create_task(_consume_loop(app))
    yield
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:  # pragma: no cover
            pass


app = FastAPI(title="Meridian Graph Builder", version="0.1.0", lifespan=lifespan)
instrument_app(app)
instrument_metrics(app, "graph-builder")


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"status": "ok", "service": "graph-builder", "version": "0.1.0"}


@app.get("/readyz")
async def readyz() -> dict[str, Any]:
    checks = {"config": "ok"}
    status = "ok"
    try:
        await container().graph_store.get_company_graph(settings.default_tenant_id, "0")
        checks["graph_store"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["graph_store"] = f"error: {exc}"
        status = "degraded"
    return {"status": status, "service": "graph-builder", "checks": checks}


@app.get("/v1/graph/{cik}")
async def graph(cik: str, tenant_id: str | None = None) -> dict[str, Any]:
    tid = tenant_id or settings.default_tenant_id
    result = await container().graph_store.get_company_graph(tid, cik)
    if not result.get("company") and not result.get("nodes"):
        raise HTTPException(status_code=404, detail="graph not found")
    return {
        **result,
        "disclaimer": "Evidence-only knowledge graph derived from public filings. Not investment advice.",
    }
