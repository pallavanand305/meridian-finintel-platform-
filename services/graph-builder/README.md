# Meridian Graph Builder

Builds a provenance-backed knowledge graph from ingested chunks.

## Run
```bash
python -m graphbuilder.cli serve
```

## Flow
Consumes chunk/filing events -> extracts entities/relations (company, person, supplier, competitor, risk, region) -> merges idempotently into Neo4j with provenance `{chunk_id, accession, section, quote}`.

## Endpoints
- `GET /healthz`, `GET /readyz`, `GET /v1/graph/{cik}`

## Config
`NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, queue settings.

## Tests
```bash
python -m pytest services/graph-builder/tests -q
```
