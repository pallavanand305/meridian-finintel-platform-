# ADR-002: Single vector collection with mandatory tenant filtering

## Context
Per-tenant collections are operationally expensive (collection sprawl, cold starts,
migrations). Sharing a collection risks cross-tenant leakage if a filter is missed.

## Decision
Use one Qdrant collection with `tenant_id` in every payload and a **mandatory** filter
applied in the storage layer, not only at call sites. The in-memory adapter mirrors the
same per-tenant key sets. Tenant context is bound from auth via contextvars. Integration
tests assert cross-tenant reads return nothing.

## Consequences
- Cheap onboarding and upgrades; one schema/index to manage.
- Isolation depends on the storage layer enforcing filters; defense-in-depth with
  tests and code review. A missed filter is a critical bug class.
- Noisy neighbors require quotas/rate limits (implemented at the gateway).

## Alternatives
Collection-per-tenant (strong isolation, high operational cost), database-per-tenant
(heaviest).
