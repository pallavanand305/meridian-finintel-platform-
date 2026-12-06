# ADR-010: OpenTelemetry, Prometheus SLOs and quality alerts

## Context
We must detect both reliability and quality failures, not just uptime.

## Decision
Instrument every HTTP service with shared Prometheus metrics (`meridian_http_*`,
`meridian_insufficient_evidence_total`), emit structured logs with request/tenant IDs,
and export traces via OpenTelemetry. Use ServiceMonitors, alert rules (5xx ratio, p95
latency, insufficient-evidence spike, ingestion failures, target down, crashloop) and
Grafana dashboards. Define SLOs in `docs/operations/slos.md`.

## Consequences
- Quality regressions (e.g., broken retrieval) page like availability issues.
- Metric cardinality must be controlled (no tenant label on high-volume metrics).
- Alert thresholds require tuning against baselines.

## Alternatives
Logs-only (slow detection), vendor APM (cost/lock-in).
