"""Tenant, membership, API key, usage, ingestion and feedback endpoints."""

from __future__ import annotations

import logging
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import client_ip, log_event
from apps.tenants.models import ApiKey, Feedback, IngestionJob, Membership, Tenant
from apps.tenants.serializers import (
    ApiKeyCreateSerializer,
    ApiKeySerializer,
    FeedbackSerializer,
    IngestionJobCreateSerializer,
    IngestionJobSerializer,
    MemberCreateSerializer,
    MembershipSerializer,
    MemberUpdateSerializer,
    TenantSerializer,
)
from apps.tenants.services import record_usage, usage_summary
from libs.common.errors import AuthorizationError
from libs.security.auth import generate_api_key
from libs.security.rbac import Permission, has_permission, require_permission

User = get_user_model()
logger = logging.getLogger(__name__)


def membership_or_deny(request) -> Membership:
    m = (
        Membership.objects.select_related("tenant")
        .filter(user=request.user, tenant_id=request.tenant_id)
        .first()
    )
    if m is None:
        raise PermissionDenied("not a member of this tenant")
    return m


def require_perm(request, permission: Permission) -> Membership:
    m = membership_or_deny(request)
    try:
        require_permission(m.role, permission)
    except AuthorizationError as exc:
        raise PermissionDenied(str(exc)) from exc
    return m


def _internal_ok(request) -> bool:
    if settings.DEBUG:
        return True
    return request.headers.get("X-Internal-Token") == settings.INTERNAL_API_TOKEN


class TenantView(APIView):
    def get(self, request):
        m = membership_or_deny(request)
        return Response(
            {
                "tenant": TenantSerializer(m.tenant).data,
                "role": m.role,
                "usage": usage_summary(m.tenant),
            }
        )


class MemberListCreateView(APIView):
    def get(self, request):
        m = membership_or_deny(request)
        members = Membership.objects.select_related("user").filter(tenant=m.tenant)
        return Response({"members": MembershipSerializer(members, many=True).data})

    def post(self, request):
        m = require_perm(request, Permission.MANAGE_MEMBERS)
        serializer = MemberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        role = serializer.validated_data["role"]
        user, created = User.objects.get_or_create(
            username=email, defaults={"email": email, "is_active": True}
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        if Membership.objects.filter(tenant=m.tenant, user=user).exists():
            return Response({"error": "already_member"}, status=status.HTTP_409_CONFLICT)
        membership = Membership.objects.create(tenant=m.tenant, user=user, role=role)
        log_event(
            tenant=m.tenant,
            actor=request.user,
            action="member.added",
            target=email,
            metadata={"role": role},
            ip=client_ip(request),
        )
        return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


class MemberDetailView(APIView):
    def _get(self, request, membership_id):
        m = membership_or_deny(request)
        target = Membership.objects.filter(tenant=m.tenant, id=membership_id).first()
        if target is None:
            return m, None
        return m, target

    def patch(self, request, membership_id):
        m = require_perm(request, Permission.MANAGE_MEMBERS)
        target = Membership.objects.filter(tenant=m.tenant, id=membership_id).first()
        if target is None:
            return Response({"error": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = MemberUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_role = serializer.validated_data["role"]
        if target.role == "owner" and new_role != "owner":
            if Membership.objects.filter(tenant=m.tenant, role="owner").count() <= 1:
                return Response(
                    {"error": "cannot_demote_last_owner"}, status=status.HTTP_400_BAD_REQUEST
                )
        target.role = new_role
        target.save(update_fields=["role"])
        log_event(
            tenant=m.tenant,
            actor=request.user,
            action="member.role_changed",
            target=str(target.id),
            metadata={"role": new_role},
            ip=client_ip(request),
        )
        return Response(MembershipSerializer(target).data)

    def delete(self, request, membership_id):
        m = require_perm(request, Permission.MANAGE_MEMBERS)
        target = Membership.objects.filter(tenant=m.tenant, id=membership_id).first()
        if target is None:
            return Response({"error": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        if (
            target.role == "owner"
            and Membership.objects.filter(tenant=m.tenant, role="owner").count() <= 1
        ):
            return Response(
                {"error": "cannot_remove_last_owner"}, status=status.HTTP_400_BAD_REQUEST
            )
        target.delete()
        log_event(
            tenant=m.tenant,
            actor=request.user,
            action="member.removed",
            target=str(membership_id),
            ip=client_ip(request),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApiKeyListCreateView(APIView):
    def get(self, request):
        m = membership_or_deny(request)
        keys = ApiKey.objects.filter(tenant=m.tenant).order_by("-created_at")
        return Response({"api_keys": ApiKeySerializer(keys, many=True).data})

    def post(self, request):
        m = require_perm(request, Permission.MANAGE_KEYS)
        serializer = ApiKeyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw, hashed = generate_api_key()
        key = ApiKey.objects.create(
            tenant=m.tenant,
            name=serializer.validated_data["name"],
            prefix=raw[:12],
            hashed_key=hashed,
            scopes=serializer.validated_data.get("scopes") or ["query"],
            created_by=request.user,
        )
        log_event(
            tenant=m.tenant,
            actor=request.user,
            action="api_key.created",
            target=str(key.id),
            metadata={"scopes": key.scopes},
            ip=client_ip(request),
        )
        payload = ApiKeySerializer(key).data
        payload["key"] = raw  # shown exactly once
        return Response(payload, status=status.HTTP_201_CREATED)


class ApiKeyDetailView(APIView):
    def delete(self, request, key_id):
        m = require_perm(request, Permission.MANAGE_KEYS)
        key = ApiKey.objects.filter(tenant=m.tenant, id=key_id).first()
        if key is None:
            return Response({"error": "not_found"}, status=status.HTTP_404_NOT_FOUND)
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])
        log_event(
            tenant=m.tenant,
            actor=request.user,
            action="api_key.revoked",
            target=str(key.id),
            ip=client_ip(request),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class UsageView(APIView):
    def get(self, request):
        m = membership_or_deny(request)
        return Response(usage_summary(m.tenant))


class UsageRecordCreateView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not _internal_ok(request):
            return Response({"error": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
        tenant_id = request.data.get("tenant_id")
        kind = request.data.get("kind", "query")
        quantity = int(request.data.get("quantity", 1))
        tenant = Tenant.objects.filter(id=tenant_id).first()
        if tenant is None:
            return Response({"error": "tenant_not_found"}, status=status.HTTP_404_NOT_FOUND)
        record_usage(tenant, kind, quantity, request.data.get("metadata") or {})
        return Response(usage_summary(tenant), status=status.HTTP_201_CREATED)


class IngestionJobListCreateView(APIView):
    def get(self, request):
        m = membership_or_deny(request)
        jobs = IngestionJob.objects.filter(tenant=m.tenant).order_by("-created_at")[:100]
        return Response({"jobs": IngestionJobSerializer(jobs, many=True).data})

    def post(self, request):
        m = require_perm(request, Permission.INGEST)
        serializer = IngestionJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        job = IngestionJob.objects.create(
            tenant=m.tenant,
            ticker=(data.get("ticker") or "").upper(),
            cik=data.get("cik") or "",
            filing_types=data.get("filing_types") or ["10-K"],
        )
        record_usage(m.tenant, "ingestion_job", 1, {"job_id": str(job.id)})
        log_event(
            tenant=m.tenant,
            actor=request.user,
            action="ingestion.requested",
            target=str(job.id),
            metadata={"ticker": job.ticker, "cik": job.cik, "types": job.filing_types},
            ip=client_ip(request),
        )
        self._forward(job)
        return Response(IngestionJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def _forward(job: IngestionJob) -> None:
        if os.environ.get("ENVIRONMENT") == "test":
            return
        url = os.environ.get("INGESTION_SERVICE_URL")
        if not url:
            return
        try:
            import httpx

            response = httpx.post(
                f"{url.rstrip('/')}/v1/ingest",
                json={
                    "ticker": job.ticker or None,
                    "cik": job.cik or None,
                    "filing_types": job.filing_types,
                },
                headers={"X-Tenant-Id": str(job.tenant_id)},
                timeout=3.0,
            )
            response.raise_for_status()
            job.status = "running"
            job.save(update_fields=["status", "updated_at"])
        except Exception as exc:  # noqa: BLE001 - record failure, keep job for replay
            logger.warning(
                "ingestion_forward_failed job=%s tenant=%s error=%s",
                job.id,
                job.tenant_id,
                exc,
            )
            job.status = "failed"
            job.result = {"error": str(exc)[:500]}
            job.save(update_fields=["status", "result", "updated_at"])


class FeedbackCreateView(APIView):
    def post(self, request):
        m = membership_or_deny(request)
        serializer = FeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        Feedback.objects.create(tenant=m.tenant, **serializer.validated_data)
        return Response({"status": "accepted"}, status=status.HTTP_201_CREATED)


__all__ = [
    "TenantView",
    "MemberListCreateView",
    "MemberDetailView",
    "ApiKeyListCreateView",
    "ApiKeyDetailView",
    "UsageView",
    "UsageRecordCreateView",
    "IngestionJobListCreateView",
    "FeedbackCreateView",
    "has_permission",
]
