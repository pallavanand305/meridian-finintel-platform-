"""Tenant context propagation.

Every request binds a tenant id. Storage adapters and log lines read from this
context, and a missing tenant raises rather than silently querying cross-tenant.
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass

from libs.common.errors import TenantIsolationError


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    request_id: str | None = None
    user_id: str | None = None
    role: str | None = None


_ctx: ContextVar[TenantContext | None] = ContextVar("meridian_tenant", default=None)


def set_tenant(
    tenant_id: str,
    *,
    request_id: str | None = None,
    user_id: str | None = None,
    role: str | None = None,
) -> Token:
    if not tenant_id:
        raise TenantIsolationError("tenant_id is required")
    return _ctx.set(
        TenantContext(tenant_id=tenant_id, request_id=request_id, user_id=user_id, role=role)
    )


def reset_tenant(token: Token) -> None:
    _ctx.reset(token)


def current_tenant() -> TenantContext:
    ctx = _ctx.get()
    if ctx is None:
        raise TenantIsolationError("no tenant context bound for this operation")
    return ctx


def tenant_filter(tenant_id: str | None = None) -> dict[str, str]:
    """Return the mandatory filter clause for a store query."""
    tid = tenant_id or current_tenant().tenant_id
    if not tid:
        raise TenantIsolationError("tenant filter cannot be empty")
    return {"tenant_id": tid}
