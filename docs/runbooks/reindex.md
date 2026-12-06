# Runbook: reindex / rebuild

Use after chunking, embedding-model, or extraction-schema changes. Reindexing is
tenant-scoped and idempotent.

## Preconditions
- New image deployed to ingestion/graph services (no schema-breaking payload change
  without a migration).
- Embedding dimension changes require a **new collection/alias**, not in-place upsert.
- Snapshot Qdrant and Neo4j before large rebuilds.

## Steps
1. Choose scope: tenant, company CIK, or accession.
2. Re-run ingestion for the scope with the new code:
   `python -m ingestion.cli ingest --ticker <TICKER> --limit <N>` (or tenant job).
3. Rebuild graph for the tenant:
   `python -m graphbuilder.cli rebuild --tenant <tenant_id>`.
4. Invalidate caches: delete `query:*:<tenant>*` keys or bump the cache namespace.
5. Validate: run retrieval eval and a golden set of queries; check citation
   accession/section/offsets; confirm `/v1/graph/{cik}`.
6. Watch insufficient-evidence rate and p95 latency for 30 minutes.

## Rollback
- Restore the prior collection snapshot/alias and graph backup; redeploy the previous
  image. Keep the old collection until validation passes.

## Notes
- Never mix embedding dimensions in one collection.
- For model changes, follow `model-rollback.md` and re-run promotion gates.
