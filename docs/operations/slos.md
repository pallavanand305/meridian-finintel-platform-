# SLOs, alerts and cost

## Service level objectives (prod)
| SLI | Target | Alert |
| --- | --- | --- |
| Query availability | 99.9% monthly | 5xx ratio > 2% for 10m (`MeridianHighErrorRate`) |
| Query latency | p95 < 2s, p99 < 5s | p95 > 2s for 10m (`MeridianHighLatency`) |
| Ingestion success | >= 99% jobs/day | failures > 5 in 30m (`MeridianIngestionFailures`) |
| Grounded answer rate | >= 90% on supported questions | insufficient-evidence spike (`MeridianInsufficientEvidenceSpike`) |
| Citation precision | >= 95% (sampled audits) | ML gate + manual review |
| DLQ depth | 0 steady state | > 100 for 15m |

## Dashboards
Grafana: request rate by service/status, p95 latency, 5xx ratio, insufficient-evidence
rate, DLQ/ingestion failures, saturation. Alerts route to on-call; quality alerts page
the ML owner.

## Capacity and cost (order-of-magnitude)
- Stateless services behind HPA; 2+ replicas in prod.
- Qdrant/Neo4j: sized by corpus and concurrency; snapshots to S3.
- RDS Multi-AZ + ElastiCache for shared state.
- Main cost drivers: embeddings/LLM tokens, vector DB RAM, egress. Controls: cache,
  batching (`max_embed_batch`), per-plan quotas, retrieval `top_k` caps, and small
  embedding models (`bge-small` class) by default.
- Track cost per 1k queries and per ingested filing; review monthly and before price
  changes. Use Spot/managed node groups for ingestion workers.

## Error budgets
Burn-rate alerts on availability and latency; freeze risky releases when >50% of the
monthly budget is consumed. Quality regressions consume the same review process even
when availability is green.
