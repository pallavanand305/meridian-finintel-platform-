# Architecture overview

Meridian is a set of small services around a shared Python library, with event-driven
ingestion and a read-optimized query path. The design goal is trust: an answer either
cites retrieved filing text that supports it, or the system says evidence is missing.

## Context

```
Analyst / Agent ──HTTPS──> API Gateway ──> Query Service ──> Qdrant (vectors)
                                │                │             Neo4j (graph)
                                │                └──────────> Redis (cache)
                                ├──> Control Plane (Django: tenants, auth, billing)
                                └──> Ingestion API

EDGAR/S3 ──> Ingestion Worker ──events──> Graph Builder
                     │                          │
                     └──> Qdrant/S3             └──> Neo4j
```

## Services

| Service | Responsibility | Key interfaces |
| --- | --- | --- |
| API Gateway | Edge authentication, scopes, quotas, rate limiting, security headers, routing | `/v1/query`, `/v1/query/stream`, `/v1/companies`, `/v1/filings/{accession}`, `/v1/graph/{cik}`, `/v1/ingest` |
| Query Service | Hybrid retrieval, graph expansion, reranking, citation enforcement, answers | `/v1/query`, `/v1/query/stream`, `/v1/companies`, `/v1/filings/{accession}`, `/v1/graph/{cik}`, `/v1/feedback` |
| Ingestion Worker | EDGAR fetch, parsing, sectioning, chunking, embeddings, persistence | CLI `ingest`/`serve`; consumes `IngestionRequested` |
| Graph Builder | Entity/relation extraction with provenance, idempotent rebuilds | event consumer; `/v1/graph/{cik}` |
| ML Inference | Embeddings API with batching and health | `/v1/embed`, `/healthz` |
| MCP Server | Agent tool interface over the same trusted services | MCP JSON-RPC `/mcp`, REST `/v1/tools` |
| Control Plane | Tenants, users, JWT/API keys, memberships, quotas, usage, audit, feedback | Django/DRF views |

## Shared libraries (`libs/`)

- `common`: settings, structured logging, tracing, retry, IDs, errors, metrics,
  deterministic embeddings.
- `schemas`: pydantic v2 request/response models and versioned event envelopes.
- `storage`: protocols plus in-memory and production adapters for vectors, graph,
  object storage, cache, and queue. Backend selection is centralized in `factory.py`.
- `security`: password/API-key hashing, JWT issue/verify, RBAC scopes, tenant context,
  prompt-injection detection/sanitization.

Keeping protocols separate from adapters is what lets the entire test suite run
in-process while production uses Qdrant, Neo4j, Redis, S3 and Postgres.

## Data model (logical)

- `Chunk`: tenant, company (CIK/name), accession, filing type/date, section, text,
  char offsets, hash, embedding. Primary retrieval unit and citation anchor.
- Graph: `Company` (keyed by CIK), `Person`, `Supplier`, `Competitor`, `RiskFactor`,
  `Region`; relations `executive_of`, `supplier_of`, `competitor_of`, `exposed_to`;
  every entity/relation stores provenance `{chunk_id, accession, section, quote}`.
- Control plane: `Tenant`, `Membership`, `ApiKey`, `UsageRecord`, `IngestionJob`,
  `Feedback`, audit events.

## Tenancy

Every request carries tenant identity (JWT claim or hashed API key lookup). Tenant
context is bound via contextvars and propagated to storage. Vector queries apply a
mandatory tenant filter; the local in-memory store mirrors this with per-tenant key
sets. Cache keys and object-storage prefixes are tenant-scoped. Cross-tenant reads are
covered by integration tests.

## Failure semantics

- Idempotent ingestion keyed by `(tenant, accession)` and content hash.
- Queue consumer retries with bounded attempts then dead-letter; replay is safe.
- Retrieval below threshold returns `insufficient_evidence=true` with no citations.
- Citation validation failure downgrades to the insufficient-evidence response.
- Gateway returns structured errors with request IDs; upstream timeouts map to 502/504.

## Scaling

Stateless FastAPI services behind an ingress with HPA; Qdrant and Neo4j scale
independently; Redis provides shared rate-limit/cache state. Ingestion and graph
builders scale by consumer group. See `deployment.md`.

## Related documents

- `data-flow.md` for the end-to-end sequence.
- `retrieval-and-evaluation.md` for ranking and the evaluation harness.
- `graph-extraction.md` for extraction schema and provenance.
- `docs/adr/` for the rationale behind these choices.
