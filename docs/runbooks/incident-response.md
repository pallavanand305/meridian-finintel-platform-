# Runbook: incident response

## Severity
- **SEV1**: cross-tenant data exposure, auth bypass, total query outage, data loss.
- **SEV2**: major feature degraded, sustained 5xx/latency breach, ingestion halted.
- **SEV3**: single-tenant issue, quality regression, non-urgent bug.

## Roles
Incident commander (coordinates), operations lead (mitigate), comms lead (status),
scribe (timeline), subject experts.

## Steps
1. **Detect & declare**: from alerts/dashboards (`docs/operations/slos.md`). Open an
   incident channel; assign roles; set severity.
2. **Stabilize**: roll back the last deploy/model (`model-rollback.md`), shed load,
   disable the failing path, or scale out. Prefer reversible mitigations.
3. **Contain security issues**: rotate keys/secrets, revoke tokens/API keys, isolate
   tenant, preserve logs/evidence. Follow legal/compliance notification requirements.
4. **Communicate**: status updates at a fixed cadence; state impact, workaround, ETA.
5. **Resolve & verify**: confirm SLOs and quality metrics recover; close the incident.
6. **Postmortem** (blameless) within 5 business days: timeline, contributing factors,
   detection gaps, action items with owners/dates.

## Key references
- Ingestion: `ingestion-failure.md`; reindex: `reindex.md`.
- DR: `disaster-recovery.md`; security: `../security/threat-model.md`.
- Metrics: `meridian_http_*`, `meridian_insufficient_evidence_total`, DLQ depth.

## Evidence to preserve
Request/tenant IDs, relevant logs/traces, deploy/image digests, model versions, queue
payloads, and access-audit records.
