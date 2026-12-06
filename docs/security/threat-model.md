# Threat model

## Assets
Tenant filing data and derived chunks/graph, control-plane credentials and API keys,
JWT signing secret, model artifacts/prompts, audit logs, billing/quota state.

## Actors
External attackers, malicious or curious tenants, compromised dependencies, insider
misuse, abusive automated agents, upstream data poisoning (crafted filings).

## Trust boundaries
Internet -> gateway; gateway -> internal services; services -> storage; ingestion ->
external EDGAR/S3; CI -> registry/cluster; agents -> MCP server.

## STRIDE summary
| Threat | Example | Controls |
| --- | --- | --- |
| Spoofing | forged JWT/API key | signature+expiry verification, hashed keys, rotation, SSO |
| Tampering | modified event/body | schema validation, versioned envelopes, signed images, immutable infra |
| Repudiation | denied action | audit logs with tenant/principal/request ID |
| Information disclosure | cross-tenant read, secret leak | mandatory tenant filters, scoped keys, secret manager, PII-minimizing logs |
| Denial of service | query flood, huge bodies | rate limits, quotas, body-size cap, HPA, timeouts |
| Elevation of privilege | role/scope bypass | RBAC at edge, least-privilege IAM/IRSA, no client-trusted role |
| Prompt injection | hostile filing text | ingress+context screening, delimiters, citation gate, no secret exposure |

## Key controls
- Tenant isolation enforced in storage (ADR-002, ADR-004) with tests.
- Citation verification and evidence-only refusal (ADR-003).
- Defense-in-depth prompt-injection handling (ADR-011) and evaluation gates.
- Secrets: environment/External Secrets only; `gitleaks` pre-commit + CI; no secrets in
  images or logs.
- Supply chain: pinned deps, `pip-audit`, Trivy scans, non-root images, minimal bases.
- Network: private subnets, NetworkPolicies, ingress with TLS, least-privilege IAM.
- Data: encryption in transit/at rest (KMS), versioned S3, retention policies.

## Residual risks
- Heuristic injection detection can miss novel attacks; model/provider behavior varies.
- Shared collection isolation depends on the storage filter invariant.
- Synthetic evals under-represent adversarial and long-tail filings.
- GitOps/CI credentials and cluster admin paths need hardened review and break-glass
  procedures.
- Manifests were not applied here; production validation is required.

## Review
Revisit on major architecture changes, new data sources/providers, incidents, and at
least annually.
