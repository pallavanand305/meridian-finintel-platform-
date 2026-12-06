# ADR-005: Idempotent, versioned ingestion

## Context
Filings can be re-fetched, events replayed from a DLQ, or workers retried after partial
failure. Duplicates corrupt retrieval and cost.

## Decision
Key work by `(tenant, accession)` and content hash; generate deterministic chunk IDs;
upsert rather than append; deduplicate graph provenance by `(chunk_id, accession)`.
Emit versioned event envelopes (`schema_version`) and parse defensively. DLQ replay
reuses the normal path.

## Consequences
- Safe retries and replays; simpler operations and cheaper storage.
- Deterministic IDs must be stable across parser/chunker changes; version them when
  semantics change and reindex rather than mutate.
- Requires content hashing at fetch time.

## Alternatives
Exactly-once delivery (hard), manual dedupe (error-prone).
