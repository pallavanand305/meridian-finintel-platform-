# Runbook: ingestion failure / DLQ replay

## Symptoms
- `IngestionJob.status=failed` or stuck `running`.
- Alert `MeridianIngestionFailures` (failed jobs or DLQ depth rising).
- Missing companies/filings after an ingest request.

## Triage
1. Identify scope: tenant, ticker/CIK, accession, filing type.
2. Check ingestion worker logs by request/tenant ID; look for HTTP 429/5xx from EDGAR,
   parse errors, embedding failures, or storage errors.
3. Inspect queue: `XLEN meridian-events`, `XLEN meridian-events-dlq`, and
   `XRANGE meridian-events-dlq - + COUNT 20`.
4. Confirm downstream health: Qdrant, S3, ml-inference, queue, and graph-builder.

## Remediation
- Transient upstream: wait for backoff, then retry:
  `python -m ingestion.cli ingest --ticker <TICKER> --limit <N>`.
- Poison event: inspect the DLQ payload, fix the cause, then replay:
  `python scripts/replay_dlq.py --limit 100 --dry-run` first, then without dry-run.
- Replay is idempotent (content hash, chunk IDs, provenance dedupe), so duplicates are
  safe.
- If a parser bug caused bad chunks, fix, deploy, then reindex the affected accessions
  (see `reindex.md`).

## Verify
- `IngestionJob` reaches `completed`; filing appears in `/v1/companies` and
  `/v1/filings/{accession}`; a targeted query returns citations.
- DLQ depth returns to zero; ingestion failure alert clears.

## Escalate
If failures span tenants or storage is unavailable, treat as an incident
(`incident-response.md`) and notify the data platform owner.
