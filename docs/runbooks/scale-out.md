# Scale-out runbook

## Signals
- p95 latency / 5xx / queue lag / Qdrant CPU-memory / Neo4j heap.

## Actions
- API/query/ingestion: HPA (CPU+RPS) via `infra/k8s/base/hpa.yaml`; raise replicas in overlay.
- Ingestion backlog: scale worker replicas; confirm idempotent keys prevent dupes.
- Qdrant/Neo4j/Postgres: scale managed node classes/storage; reindex only via `reindex.md`.
- Rate limits/quotas: adjust per-tenant plan in control plane, not by disabling gateway limits.

## Verify
- `kubectl get hpa,pods -n meridian`
- Grafana dashboard `platform/observability/grafana-dashboard.json` and Prometheus alerts.
