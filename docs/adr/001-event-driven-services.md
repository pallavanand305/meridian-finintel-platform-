# ADR-001: Event-driven services in a modular monorepo

## Context
Ingestion is bursty and slow (downloads, parsing, embeddings) while queries are
latency-sensitive. We need independent scaling and clear ownership without the
coordination cost of many repositories.

## Decision
Use small services (gateway, query, ingestion, graph, ml-inference, mcp, control-plane)
in one monorepo that share `libs/`. Ingestion communicates via versioned events on a
queue; query reads storage directly. Tests run in-process against protocol-based
in-memory adapters.

## Consequences
- Services scale and fail independently; ingestion retries/DLQ do not affect queries.
- Shared schemas/config reduce drift; a monorepo keeps refactors atomic.
- Requires disciplined module boundaries and contract tests (provided).
- Queue/consumer operations add deployment complexity.

## Alternatives
Monolith (simpler, but couples slow ingestion to query latency), many repos (more
overhead than warranted at this scale).
