# Meridian API Gateway

Edge service for Meridian FinIntel. Responsibilities:
- Verifies JWT/API key with control-plane and enforces RBAC scopes.
- Per-tenant/per-key rate limiting and quota checks.
- Request IDs, CORS/input limits, and routing to query/control/ingestion services.

## Run
```bash
uvicorn gateway.main:app --host 0.0.0.0 --port 8080
```

## Endpoints
- `GET /healthz`, `GET /readyz`
- `POST /v1/query`, `POST /v1/query/stream`
- `GET /v1/companies`, `GET /v1/filings/{accession}`, `GET /v1/graph/{cik}`
- `POST /v1/ingest`, `POST /v1/feedback`

## Config
Uses `libs.common.config.Settings` (`CONTROL_PLANE_URL`, `QUERY_SERVICE_URL`, `REDIS_URL`, JWT/limits). See root `.env.example`.

## Notes
No secrets in code; tenant identity is propagated on every upstream call. Not investment advice.
