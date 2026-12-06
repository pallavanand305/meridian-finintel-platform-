# Graph extraction

## Purpose

The graph adds relational context that dense retrieval misses: who runs a company,
who supplies it, who competes with it, and which risks/regions it is exposed to. It
also provides provenance so graph-derived context can be cited like any other chunk.

## Schema

Entities:

| Type | Example key | Attributes |
| --- | --- | --- |
| Company | `Company:<CIK>` | name, ticker, cik |
| Person | `Person:<normalized name>` | role/title |
| Supplier | `Supplier:<name>` | relationship context |
| Competitor | `Competitor:<name>` | relationship context |
| RiskFactor | `RiskFactor:<normalized label>` | category, severity |
| Region | `Region:<name>` | geography |

Relations:

- `executive_of` (Person -> Company)
- `supplier_of` (Supplier -> Company)
- `competitor_of` (Competitor -> Company)
- `exposed_to` (Company -> RiskFactor/Region)

Company nodes are keyed by CIK so the query service's `/v1/graph/{cik}` endpoint and
graph expansion agree on identity. Extraction is constrained to a strict JSON schema
(`EXTRACTION_SCHEMA`), and failures are logged and skipped rather than poisoning the
graph.

## Provenance and idempotency

Every entity and relation carries provenance entries:

```json
{"chunk_id": "...", "accession": "...", "section": "Item 1A Risk Factors", "quote": "..."}
```

Provenance is deduplicated by `(chunk_id, accession)` on merge, so replayed events or
rebuilds do not inflate nodes/edges. The builder processes chunk events, skips chunks
already reflected, and supports a tenant-scoped `rebuild`.

## Flow

1. `ChunkEmbedded` event arrives (tenant, chunk, accession, CIK, section).
2. Extractor produces entities/relations with quotes.
3. Builder merges into Neo4j (or in-memory store) with provenance.
4. Query service anchors intents to graph entities, expands relations, and retrieves
   provenance chunks as additional evidence.

## Testing

`services/graph-builder/tests/` covers schema validation, keying by CIK, provenance
merging/dedup, idempotent rebuilds, and the graph endpoint. The retrieval evaluation
in `ml/evaluation/retrieval_eval.py` demonstrates graph expansion turning a recall@1 of
0 into 1 on multi-hop cases.

## Risks and mitigations

- **Extraction hallucination**: strict schema, quote-based provenance, confidence
  thresholds, and human-auditable citations.
- **Entity collisions**: canonical keys and CIK anchoring; ambiguous people/companies
  can be held for review rather than merged.
- **Stale graph**: rebuilds are tenant-scoped and replay-safe; version graph schema
  changes with migrations.
