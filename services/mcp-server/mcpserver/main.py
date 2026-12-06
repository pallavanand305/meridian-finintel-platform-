"""MCP server over HTTP.

Implements the JSON-RPC subset used by MCP clients (initialize, tools/list,
tools/call) plus a plain REST facade for tests and simple integrations. Every
tool call is tenant-scoped via the X-Tenant-Id header and returns evidence with
the mandatory not-investment-advice disclaimer.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from libs.common.config import get_settings
from libs.common.logging import configure_logging
from libs.common.metrics import instrument_metrics
from libs.common.tracing import instrument_app, setup_tracing
from mcpserver.upstream import Upstream

configure_logging("mcp-server")
setup_tracing("mcp-server")
settings = get_settings()
_upstream: Upstream | None = None


def upstream() -> Upstream:
    global _upstream
    if _upstream is None:
        _upstream = Upstream(settings)
    return _upstream


app = FastAPI(title="Meridian MCP Server", version="0.1.0")
instrument_app(app)
instrument_metrics(app, "mcp-server")

TOOLS: dict[str, dict[str, Any]] = {
    "search_filings": {
        "description": "Answer a question using indexed SEC filings with verifiable citations.",
        "inputSchema": {
            "type": "object",
            "required": ["question"],
            "properties": {
                "question": {"type": "string"},
                "company_ciks": {"type": "array", "items": {"type": "string"}},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
            },
        },
    },
    "get_filing": {
        "description": "Fetch metadata for a filing by accession number.",
        "inputSchema": {
            "type": "object",
            "required": ["accession"],
            "properties": {"accession": {"type": "string"}},
        },
    },
    "graph_query": {
        "description": "Return the evidence-backed knowledge graph for a company CIK.",
        "inputSchema": {
            "type": "object",
            "required": ["cik"],
            "properties": {"cik": {"type": "string"}},
        },
    },
    "list_companies": {
        "description": "List companies with indexed filings for the tenant.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    "ingest_filings": {
        "description": "Request ingestion of recent filings for a ticker or CIK.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "cik": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 40, "default": 5},
                "filing_types": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class RpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Any = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


async def call_tool(name: str, arguments: dict[str, Any], tenant: str) -> dict[str, Any]:
    client = upstream()
    if name == "search_filings":
        question = arguments.get("question")
        if not question:
            raise HTTPException(status_code=422, detail="question is required")
        filters = {}
        if arguments.get("company_ciks"):
            filters["company_ciks"] = arguments["company_ciks"]
        payload = {"question": question, "top_k": arguments.get("top_k", 8)}
        if filters:
            payload["filters"] = filters
        return await client.query(tenant, payload)
    if name == "get_filing":
        return await client.filing(tenant, str(arguments.get("accession", "")))
    if name == "graph_query":
        return await client.graph(tenant, str(arguments.get("cik", "")))
    if name == "list_companies":
        return await client.companies(tenant)
    if name == "ingest_filings":
        return await client.ingest(tenant, arguments)
    raise HTTPException(status_code=404, detail=f"unknown tool: {name}")


def _content(result: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": False}


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"status": "ok", "service": "mcp-server", "version": "0.1.0"}


@app.get("/readyz")
async def readyz() -> dict[str, Any]:
    return {"status": "ok", "service": "mcp-server", "checks": {"config": "ok"}}


@app.get("/v1/tools")
async def list_tools() -> dict[str, Any]:
    return {
        "tools": [{"name": name, **spec} for name, spec in TOOLS.items()],
        "disclaimer": settings.disclaimer,
    }


@app.post("/v1/tools/{name}/call")
async def rest_call(
    name: str,
    call: ToolCall,
    x_tenant_id: str | None = Header(default=None),
) -> dict[str, Any]:
    tenant = x_tenant_id or settings.default_tenant_id
    if name not in TOOLS:
        raise HTTPException(status_code=404, detail=f"unknown tool: {name}")
    result = await call_tool(name, call.arguments, tenant)
    return {**result, "disclaimer": settings.disclaimer}


@app.post("/mcp")
async def rpc(
    request: RpcRequest,
    x_tenant_id: str | None = Header(default=None),
) -> Any:
    tenant = x_tenant_id or settings.default_tenant_id
    result: dict[str, Any]
    if request.method == "initialize":
        result = {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "meridian-finintel", "version": "0.1.0"},
            "capabilities": {"tools": {}},
        }
    elif request.method == "tools/list":
        result = {"tools": [{"name": name, **spec} for name, spec in TOOLS.items()]}
    elif request.method == "tools/call":
        params = request.params
        name = params.get("name", "")
        if name not in TOOLS:
            return JSONResponse(
                status_code=200,
                content={
                    "jsonrpc": "2.0",
                    "id": request.id,
                    "error": {"code": -32602, "message": f"unknown tool: {name}"},
                },
            )
        try:
            tool_result = await call_tool(name, params.get("arguments", {}), tenant)
        except HTTPException as exc:
            return JSONResponse(
                status_code=200,
                content={
                    "jsonrpc": "2.0",
                    "id": request.id,
                    "error": {"code": -32000, "message": str(exc.detail)},
                },
            )
        result = _content(tool_result)
    else:
        return JSONResponse(
            status_code=200,
            content={
                "jsonrpc": "2.0",
                "id": request.id,
                "error": {"code": -32601, "message": "method not found"},
            },
        )
    return {"jsonrpc": "2.0", "id": request.id, "result": result}
