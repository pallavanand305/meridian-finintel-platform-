"""Audit helpers used across control-plane views."""

from __future__ import annotations

from typing import Any

from apps.audit.models import AuditEvent


def log_event(
    *,
    tenant=None,
    actor=None,
    action: str,
    target: str = "",
    metadata: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditEvent:
    return AuditEvent.objects.create(
        tenant=tenant,
        actor=actor,
        action=action,
        target=target,
        metadata=metadata or {},
        ip=ip,
    )


def client_ip(request) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")
