# ADR-004: Multi-tenant isolation by construction

## Context
Tenants may be competitors. Leakage is unacceptable across storage, cache, logs and
queues.

## Decision
Bind tenant identity once at the edge (JWT claim verified by the control plane, or a
hashed API key). Propagate via contextvars. Scope vector payloads, graph keys, cache
keys, S3 prefixes, queue messages and database rows by tenant. Enforce RBAC roles and
scopes at the gateway. Audit tenant-scoped actions. Log tenant ID, never raw secrets.

## Consequences
- Consistent isolation across backends and a testable invariant.
- Slightly more complex keys and queries; unavoidable for correctness.
- Logs/analytics must be tenant-aware for support without data bleed.

## Alternatives
Account-per-deployment (costly), relying on application filters only (unsafe).
