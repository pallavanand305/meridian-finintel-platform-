# Data flow

## Ingestion

1. **Request**: `POST /v1/ingest` (gateway) or CLI validates ticker/CIK, filing types,
   and limit; the control plane records an `IngestionJob`.
2. **Fetch**: `IngestionRequested` event is published. The worker resolves CIK, lists
   filings from EDGAR, and downloads documents (retry with backoff on 429/5xx).
3. **Raw storage**: bytes are written to S3 under `tenant/raw/<accession>` with a
   content hash for deduplication.
4. **Parse**: `ingestion.parsers.html`/`pdf` produce a `ParsedDocument` (text +
   sections). `detect_sections` recognizes Items (1, 1A, 7, 7A, 8, etc.).
5. **Chunk**: `chunkers.semantic.chunk_document` splits by section and sentence
   boundaries with overlap, preserving char offsets and hashes.
6. **Embed**: chunks are embedded (sentence-transformers in production, deterministic
   hashing in tests) and upserted into Qdrant with tenant/company/accession/section
   payload; parsed text is stored in S3.
7. **Events**: `FilingIngested` and per-chunk `ChunkEmbedded` events are emitted.
8. **Graph**: `GraphBuilder` consumes chunk events, extracts entities/relations with
   provenance, merges idempotently into Neo4j, and exposes `/v1/graph/{cik}`.

Idempotency: `(tenant, accession)` content hashes and chunk IDs make replays and
duplicate filings safe. DLQ replay uses the same path.

## Query

1. Gateway authenticates JWT/API key -> tenant, role, scopes, quota, remaining.
2. Redis rate limit per tenant per minute; quota checked; request context bound.
3. Query service rewrites the question (intent keywords, entity hints), producing
   subqueries.
4. Dense and lexical retrieval run per subquery with tenant + optional company
   filters; results are fused with reciprocal rank fusion.
5. Intent types (executive/supplier/competitor/risk/region) anchor graph lookups;
   graph expansion adds related chunks/entities and reserved result slots.
6. Candidates are reranked (relevance, section priors, recency, graph support).
7. If the best score is below `min_retrieval_score`, return insufficient evidence.
8. The LLM is prompted with numbered, sanitized context; the answer must cite
   `[n]` references.
9. Citation validation maps references back to retrieved chunks; unknown/unsupported
   citations downgrade the answer.
10. Response includes answer, citations (accession, section, offsets, quote),
    confidence, disclaimer, request ID. Cached by `(tenant, normalized question,
    filters)` with TTL.

## Streaming

`/v1/query/stream` emits server-sent events: retrieval metadata, answer tokens, then
a final event with citations and disclaimer. The final event is identical in shape to
the non-streaming payload so clients can validate consistently.

## Feedback

`POST /v1/feedback` stores rating/reason against a request ID for evaluation and
quality monitoring; feedback is tenant-scoped and audited.

## Observability points

- Request metrics at gateway and services (`meridian_http_*`).
- `meridian_insufficient_evidence_total` increments on refusals; alert when it spikes.
- Structured logs carry request ID, tenant ID, route, latency, status.
- OpenTelemetry traces span gateway -> query -> storage/LLM adapters.
