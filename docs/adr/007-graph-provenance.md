# ADR-007: Graph expansion with chunk provenance

## Context
Dense retrieval misses relational/multi-hop questions (executives, suppliers,
competitors, exposures) that a graph captures well.

## Decision
Extract entities/relations with a strict schema and attach provenance to every
entity/relation back to the source chunk. During retrieval, anchor intents to graph
entities and add provenance chunks to the candidate set with reserved slots before
reranking. Key companies by CIK.

## Consequences
- Improves recall on relational questions (demonstrated 0 -> 1 recall@1 on eval cases).
- Graph-derived evidence remains citable and auditable.
- Requires extraction quality controls and idempotent merges.

## Alternatives
Dense-only (misses multi-hop), graph-only (poor semantic recall).
