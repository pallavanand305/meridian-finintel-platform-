# Data handling and retention

## Classification
- **Public**: SEC filings (public domain) but still tenant-scoped in our system.
- **Confidential**: tenant queries, feedback, usage/billing, audit logs.
- **Secret**: JWT signing key, API keys, DB/Redis/S3 credentials, encryption keys.

## Handling
- Public filing content is stored per tenant prefix to keep isolation and audit simple.
- Secrets are never logged, embedded in images, or committed; managed via Secrets
  Manager/External Secrets. API keys are stored only as hashes.
- Logs include tenant/request IDs and operational metadata; avoid raw query text and
  document bodies in logs at info level.
- PII in filings is treated as sensitive: access-controlled, encrypted, and not used for
  model training without review.

## Retention (defaults, configurable per contract)
| Data | Retention |
| --- | --- |
| Raw/parsed filings | life of tenant + legal hold |
| Chunks/embeddings | rebuilt on change; removed with tenant |
| Queries/answers | 90 days (analytics), then aggregate only |
| Audit logs | 1 year (prod), immutable |
| Usage/billing | 7 years |
| Backups | per store policy (see DR runbook) |

## Deletion
Tenant offboarding: revoke keys, disable memberships, delete tenant-scoped vectors,
graph nodes, objects, cache keys and rows; retain only legally required billing/audit
records. Deletion is verified by a scoped query returning no results.

## Residency and access
Pin data to the configured region; restrict production access via IAM/IRSA and
break-glass with audit. Support export of tenant data on request.
