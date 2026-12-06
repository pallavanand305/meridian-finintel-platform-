# Meridian FinIntel — API Reference

> **Not investment advice.** Every answer carries a disclaimer. The API refuses to
> answer when retrieved evidence is insufficient.

---

## Base URLs

| Environment | URL |
|---|---|
| Local (Docker Compose) | `http://localhost:8080` |
| Dev cluster | `https://api.dev.meridian.example.com` (replace with real domain) |
| Production | `https://api.meridian.example.com` (replace with real domain) |

The API gateway handles authentication, rate limiting, and routing. All paths below
are relative to the gateway base URL.

---

## Authentication

All endpoints (except `/healthz`, `/readyz`) require one of:

| Method | Header | Example |
|---|---|---|
| JWT Bearer | `Authorization: Bearer <token>` | Obtained from Control Plane `/api/v1/auth/login` |
| API Key | `X-API-Key: mfi_<key>` | Issued via Control Plane `/api/v1/api-keys` |

Tokens and API keys are tenant-scoped. All requests are additionally tagged with
`X-Tenant-Id` and `X-Request-Id` by the gateway.

---

## Rate limits and quotas

| Limit | Value |
|---|---|
| Per-tenant per-minute | 120 requests (configurable) |
| Monthly query quota | 100 (free) / 10,000 (pro) / 1,000,000 (enterprise) |
| Request body | 1 MB |
| Question length | 2,000 characters |
| Max top_k | 50 |

Exceeded limits return HTTP `429`.

---

## Query Service endpoints

### `POST /v1/query` — Ask a question

Returns a grounded answer with citations, or an explicit "insufficient evidence" response.

**Request body:**
```json
{
  "question": "What are Apple's principal supply chain risks?",
  "top_k": 8,
  "filters": {
    "company_ciks": ["320193"],
    "filing_types": ["10-K"],
    "date_from": "2023-01-01",
    "date_to": "2024-12-31"
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `question` | string | ✅ | Natural-language question (max 2,000 chars) |
| `top_k` | int | ❌ | Retrieval results to consider (1–50, default 8) |
| `filters.company_ciks` | string[] | ❌ | SEC CIK numbers to scope results |
| `filters.filing_types` | string[] | ❌ | `10-K`, `10-Q`, `8-K` |
| `filters.date_from` | date | ❌ | ISO 8601 date, inclusive |
| `filters.date_to` | date | ❌ | ISO 8601 date, inclusive |

**Response (200):**
```json
{
  "answer": "Apple faces significant supply chain concentration risk in China...",
  "citations": [
    {
      "chunk_id": "0000320193-24-000001-0012",
      "accession": "0000320193-24-000001",
      "company_name": "Apple Inc.",
      "section": "Risk Factors",
      "text": "...supply chain disruptions and component shortages...",
      "score": 0.892
    }
  ],
  "insufficient_evidence": false,
  "rewritten_query": "What are Apple's principal supply chain risks risk factors",
  "disclaimer": "This is evidence-only research output generated from public filings. It is not investment advice.",
  "request_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
}
```

If evidence is below the threshold, `insufficient_evidence: true`, `answer` describes
the gap, and `citations` is empty.

**Example:**
```bash
curl -s -X POST https://api.meridian.example.com/v1/query \
  -H "X-API-Key: mfi_<your-key>" \
  -H "Content-Type: application/json" \
  -d '{"question":"What are the principal risk factors for Apple?","top_k":8,"filters":{"company_ciks":["320193"]}}' \
  | python -m json.tool
```

---

### `POST /v1/query/stream` — Streaming answer (SSE)

Same request body as `/v1/query`. Returns a Server-Sent Events stream.

Each event is a JSON delta:
```
data: {"delta": "Apple faces significant "}
data: {"delta": "supply chain concentration risk..."}
data: {"done": true, "citations": [...], "disclaimer": "..."}
```

**Example:**
```bash
curl -N -X POST https://api.meridian.example.com/v1/query/stream \
  -H "X-API-Key: mfi_<your-key>" \
  -H "Content-Type: application/json" \
  -d '{"question":"Summarise MSFT revenue trends"}'
```

---

### `GET /v1/companies` — List ingested companies

Returns companies for which the tenant has ingested filings.

**Response (200):**
```json
{
  "companies": [
    {"cik": "320193", "name": "Apple Inc.", "ticker": "AAPL", "filing_count": 12},
    {"cik": "789019", "name": "Microsoft Corporation", "ticker": "MSFT", "filing_count": 8}
  ],
  "disclaimer": "..."
}
```

---

### `GET /v1/graph/{cik}` — Company knowledge graph

Returns entity nodes and edges extracted from ingested filings for a company.

```bash
curl -s https://api.meridian.example.com/v1/graph/320193 \
  -H "X-API-Key: mfi_<your-key>" | python -m json.tool
```

**Response (200):**
```json
{
  "company": {"cik": "320193", "name": "Apple Inc.", "type": "Company"},
  "nodes": [
    {"id": "tsmc-320193", "name": "TSMC", "type": "Supplier"},
    {"id": "region-cn-320193", "name": "China", "type": "Region"}
  ],
  "edges": [
    {"source": "320193", "target": "tsmc-320193", "type": "exposed_to"},
    {"source": "320193", "target": "region-cn-320193", "type": "operates_in"}
  ]
}
```

---

### `GET /v1/filings/{accession}` — Filing metadata

```bash
curl -s "https://api.meridian.example.com/v1/filings/0000320193-24-000001" \
  -H "X-API-Key: mfi_<your-key>"
```

---

### `GET /v1/usage` — Quota status

```json
{
  "tenant_id": "...",
  "plan_quota": 10000,
  "used": 42,
  "remaining": 9958,
  "disclaimer": "..."
}
```

---

## Ingestion endpoint

### `POST /v1/ingest` — Trigger filing ingestion

Requires `ingest` scope on the API key (or owner/admin JWT).

**Request body:**
```json
{
  "ticker": "AAPL",
  "filing_types": ["10-K", "10-Q"],
  "limit": 5
}
```

**Response (202):**
```json
{"job_id": "...", "status": "queued", "message": "Ingestion job queued"}
```

---

## Control Plane endpoints

The control plane (`http://localhost:8000` / internal `control-plane:8000`) manages
tenants, users, billing, and audit.

### Auth

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/auth/signup` | Register a new tenant + owner account |
| `POST` | `/api/v1/auth/login` | Obtain JWT access + refresh tokens |
| `POST` | `/api/v1/auth/refresh` | Rotate access token using a refresh token |
| `GET` | `/api/v1/auth/me` | Current user profile + disclaimer |
| `POST` | `/api/v1/auth/verify` | Verify JWT or API key (used by gateway) |

**Signup example:**
```bash
curl -s -X POST http://localhost:8000/api/v1/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"owner@acme.com","password":"Str0ng!Pass","tenant_name":"ACME Research"}'
```

**Response:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "role": "owner",
  "tenant": {"id": "...", "name": "ACME Research", "plan": "free"}
}
```

---

### API Keys

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/api-keys` | List tenant API keys |
| `POST` | `/api/v1/api-keys` | Create a new API key (owner only) |
| `DELETE` | `/api/v1/api-keys/{key_id}` | Revoke an API key |

Keys start with `mfi_` and are shown in plaintext only once at creation.

**Create key:**
```bash
curl -s -X POST http://localhost:8000/api/v1/api-keys \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"name":"CI integration key","scopes":["query","ingest"]}'
```

---

### Team members

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/members` | List team members |
| `POST` | `/api/v1/members` | Invite a member (owner only) |
| `PATCH` | `/api/v1/members/{id}` | Change role |
| `DELETE` | `/api/v1/members/{id}` | Remove member (cannot remove last owner) |

Roles: `owner` > `admin` > `analyst` > `viewer`.

---

### Usage and billing

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/usage` | Current period usage vs quota |
| `GET` | `/api/v1/billing/subscription` | Current plan |
| `PATCH` | `/api/v1/billing/subscription` | Change plan (`free`/`pro`/`enterprise`) |

---

### Audit log

```bash
GET /api/v1/audit
```

Returns the last 100 audit events for the tenant:
```json
{"events": [{"action": "api_key.created", "actor": "owner@acme.com", "timestamp": "..."}]}
```

---

## Health endpoints (unauthenticated)

| Path | Service | Returns |
|---|---|---|
| `GET /healthz` | All services | `{"status":"ok"}` — liveness |
| `GET /readyz` | All services | `{"status":"ok","checks":{...}}` — readiness |

---

## Error format

All errors follow a consistent envelope:

```json
{
  "error": "invalid_credentials",
  "detail": "token expired",
  "request_id": "3fa85f64-..."
}
```

| HTTP status | Meaning |
|---|---|
| 400 | Bad request / validation error |
| 401 | Missing or invalid credentials |
| 403 | Insufficient RBAC permissions |
| 409 | Conflict (e.g., duplicate email) |
| 413 | Request body too large (>1 MB) |
| 429 | Rate limit or quota exceeded |
| 500 | Internal error (request_id included for support) |

---

## OpenAPI spec (auto-generated)

Live OpenAPI JSON is served at `/openapi.json` by each FastAPI service:

- Gateway: `http://localhost:8080/openapi.json`
- Query service: `http://localhost:8001/openapi.json`
- Ingestion worker: `http://localhost:8002/openapi.json`

Swagger UI: `http://localhost:8080/docs`
ReDoc: `http://localhost:8080/redoc`
