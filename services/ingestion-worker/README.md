# Meridian Ingestion Worker

Ingests real SEC EDGAR filings into the tenant-scoped index.

## Run
```bash
python -m ingestion.cli ingest --ticker AAPL --limit 2
python -m ingestion.cli serve
```

## Flow
EDGAR fetch (descriptive User-Agent, <=10 rps) -> raw S3/MinIO -> parse HTML/PDF -> section detect -> semantic chunking -> embed -> Qdrant upsert -> events. Idempotent by `(tenant, accession)`/content hash; failures go to DLQ (see `scripts/replay_dlq.py`).

## Config
`EDGAR_USER_AGENT`, `EDGAR_CONTACT_EMAIL`, `EDGAR_MAX_RPS`, `S3_*`, `QDRANT_*`, `QUEUE_*`, `DEFAULT_TENANT_ID`.

## Tests
```bash
python -m pytest services/ingestion-worker/tests -q
```
