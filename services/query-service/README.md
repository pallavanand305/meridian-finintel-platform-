# Meridian Query Service

Evidence-backed query/RAG service. Answers only from retrieved filing passages and returns verifiable citations or `insufficient_evidence`.

## Run
```bash
uvicorn queryservice.main:app --host 0.0.0.0 --port 8001
```

## Endpoints
- `POST /v1/query` - grounded answer with citations
- `POST /v1/query/stream` - SSE stream (retrieval, tokens, final)
- `GET /v1/companies`, `GET /v1/filings/{accession}`, `GET /v1/graph/{cik}`
- `POST /v1/feedback`
- `GET /healthz`, `GET /readyz`

## Pipeline
Query rewrite -> hybrid retrieval (dense+lexical RRF) -> graph expansion -> rerank -> min-evidence gate -> LLM answer -> citation validation. Tenant filter is mandatory.

## Config
`QDRANT_URL`, `REDIS_URL`, `NEO4J_URI`, `LLM_PROVIDER` (default `stub`), limits/timeouts via `libs.common.config.Settings`.

## Tests
```bash
python -m pytest services/query-service/tests -q
```
