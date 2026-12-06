# ADR-012: MCP tool server and enterprise SSO

## Context
Agents need a safe, scoped interface to the platform, and enterprise buyers require
identity federation.

## Decision
Expose MCP JSON-RPC (`initialize`, `tools/list`, `tools/call`) plus a REST mirror for
tools: search_filings, get_filing, graph_query, list_companies, ingest_filings. Tools
reuse gateway/query APIs, remain tenant-scoped via `X-Tenant-Id` and upstream auth, and
never bypass citation/tenancy controls. Support OIDC (JWT/JWKS with role mapping) and
SAML assertion parsing/validation in `ee/sso`, keeping enterprise features isolated.

## Consequences
- Agents get a standard tool surface without weakening trust boundaries.
- MCP inputs must be validated like any public API (done via schemas).
- SSO is an EE module; core remains usable without it.

## Alternatives
Bespoke agent API (no ecosystem), embedding SSO in core (couples deployments).
