"""Usage metering and quota helpers."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from apps.tenants.models import UsageRecord


def month_start():
    now = timezone.now()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def quota_for(tenant) -> int:
    return settings.PLAN_QUOTAS.get(tenant.plan, settings.PLAN_QUOTAS["free"])


def used_queries(tenant) -> int:
    total = UsageRecord.objects.filter(
        tenant=tenant, kind="query", occurred_at__gte=month_start()
    ).aggregate(total=Sum("quantity"))["total"]
    return int(total or 0)


def record_usage(tenant, kind: str, quantity: int = 1, metadata: dict | None = None) -> UsageRecord:
    return UsageRecord.objects.create(
        tenant=tenant, kind=kind, quantity=quantity, metadata=metadata or {}
    )


def usage_summary(tenant) -> dict:
    by_kind = {
        row["kind"]: int(row["total"] or 0)
        for row in UsageRecord.objects.filter(tenant=tenant, occurred_at__gte=month_start())
        .values("kind")
        .annotate(total=Sum("quantity"))
    }
    quota = quota_for(tenant)
    used = by_kind.get("query", 0)
    return {
        "tenant_id": str(tenant.id),
        "plan": tenant.plan,
        "period_start": month_start().isoformat(),
        "quota": quota,
        "used": used,
        "remaining": max(quota - used, 0),
        "by_kind": by_kind,
    }
