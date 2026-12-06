"""Audit log search (tenant-scoped, permission-gated)."""

from __future__ import annotations

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditEvent
from apps.audit.serializers import AuditEventSerializer
from apps.tenants.views import require_perm
from libs.security.rbac import Permission


class AuditListView(APIView):
    def get(self, request):
        m = require_perm(request, Permission.VIEW_AUDIT)
        queryset = AuditEvent.objects.filter(tenant=m.tenant).select_related("actor")
        action = request.query_params.get("action")
        if action:
            queryset = queryset.filter(action=action)
        since = request.query_params.get("since")
        if since:
            queryset = queryset.filter(created_at__gte=since)
        try:
            limit = min(int(request.query_params.get("limit", "100")), 500)
        except ValueError:
            limit = 100
        events = queryset[:limit]
        return Response(
            {"events": AuditEventSerializer(events, many=True).data, "count": len(events)}
        )
