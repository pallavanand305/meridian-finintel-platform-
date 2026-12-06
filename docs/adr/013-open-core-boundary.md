# Open-core boundary

## Core (Apache-2.0)
All code outside `ee/`: ingestion, retrieval/citations, graph, ML pipeline/eval, gateway/control plane, infra manifests, docs.

## Enterprise (`ee/`)
- SSO (OIDC/SAML, Entra mapping) - `ee/sso/`
- Advanced RBAC/policy, longer audit retention, higher quotas/limits
- Managed/cloud-only operational integrations

## Rules
- Core must be fully usable without `ee/`.
- No secret keys or proprietary data in repo.
- New enterprise-only features go under `ee/` with clear interfaces.
