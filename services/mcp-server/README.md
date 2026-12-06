# Meridian MCP Server

MCP/REST tool surface for agents over trusted Meridian services.

## Run
```bash
uvicorn mcpserver.main:app --host 0.0.0.0 --port 8005
```

## Endpoints
- `POST /mcp` - JSON-RPC (`tools/list`, `tools/call`)
- REST tools: `/v1/tools/search_filings`, `/v1/tools/ask_with_citations`, `/v1/tools/get_company_graph`
- `GET /healthz`, `GET /readyz`

## Security
Tenant-scoped; expects authenticated upstream context. Tool calls are auditable. No secrets in code.

## Tests
```bash
python -m pytest services/mcp-server/tests -q
```
