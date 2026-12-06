"""Auth, health and the internal verify endpoint used by the gateway."""

from __future__ import annotations

import secrets
import uuid

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, connections, transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import client_ip, log_event
from apps.billing.models import Subscription
from apps.tenants.models import ApiKey, Membership, Tenant
from apps.tenants.services import quota_for, used_queries
from libs.common.errors import AuthorizationError
from libs.security.auth import create_access_token, decode_token, hash_api_key
from libs.security.rbac import Role

User = get_user_model()
_REFRESH_MINUTES = 60 * 24 * 7


def _issue_tokens(user, tenant, role: str) -> dict:
    access = create_access_token(
        str(user.id),
        tenant_id=str(tenant.id),
        role=role,
        expires_minutes=settings.JWT_EXPIRES_MINUTES,
    )
    refresh = create_access_token(
        str(user.id),
        tenant_id=str(tenant.id),
        role=role,
        expires_minutes=_REFRESH_MINUTES,
        extra={"typ": "refresh"},
    )
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": settings.JWT_EXPIRES_MINUTES * 60,
    }


def _unique_slug(name: str) -> str:
    base = slugify(name)[:180] or "tenant"
    for _ in range(10):
        candidate = f"{base}-{secrets.token_hex(3)}"
        if not Tenant.objects.filter(slug=candidate).exists():
            return candidate
    return f"{base}-{uuid.uuid4().hex[:8]}"


def _membership_for(user, tenant_id):
    return (
        Membership.objects.select_related("tenant").filter(user=user, tenant_id=tenant_id).first()
    )


class HealthView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok", "service": "control-plane", "version": "0.1.0"})


class ReadyView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
            db = "ok"
            status_code = status.HTTP_200_OK
        except Exception as exc:  # noqa: BLE001
            db = f"error: {exc}"
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {"status": "ok" if db == "ok" else "degraded", "checks": {"db": db}}, status=status_code
        )


class SignupView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        from apps.accounts.serializers import SignupSerializer

        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        email = data["email"].strip().lower()
        if User.objects.filter(username=email).exists():
            return Response({"error": "email_already_registered"}, status=status.HTTP_409_CONFLICT)
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=email, email=email, password=data["password"]
                )
                tenant = Tenant.objects.create(
                    name=data["tenant_name"], slug=_unique_slug(data["tenant_name"])
                )
                membership = Membership.objects.create(
                    tenant=tenant, user=user, role=Role.OWNER.value
                )
                Subscription.objects.create(
                    tenant=tenant,
                    provider=settings.__dict__.get("BILLING_PROVIDER", "mock"),
                    plan=tenant.plan,
                    status="active",
                )
                log_event(
                    tenant=tenant,
                    actor=user,
                    action="tenant.signup",
                    target=str(tenant.id),
                    metadata={"email": email},
                    ip=client_ip(request),
                )
        except IntegrityError:
            return Response({"error": "signup_conflict"}, status=status.HTTP_409_CONFLICT)

        tokens = _issue_tokens(user, tenant, membership.role)
        return Response(
            {
                "user": {"id": str(user.id), "email": email},
                "tenant": {
                    "id": str(tenant.id),
                    "name": tenant.name,
                    "slug": tenant.slug,
                    "plan": tenant.plan,
                },
                "role": membership.role,
                **tokens,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        from apps.accounts.serializers import LoginSerializer

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = authenticate(request, username=email, password=serializer.validated_data["password"])
        if user is None:
            return Response({"error": "invalid_credentials"}, status=status.HTTP_401_UNAUTHORIZED)
        membership = (
            Membership.objects.select_related("tenant")
            .filter(user=user)
            .order_by("created_at")
            .first()
        )
        if membership is None:
            return Response({"error": "no_tenant"}, status=status.HTTP_403_FORBIDDEN)
        log_event(
            tenant=membership.tenant,
            actor=user,
            action="auth.login",
            metadata={"email": email},
            ip=client_ip(request),
        )
        return Response(
            {
                "user": {"id": str(user.id), "email": user.email},
                "tenant_id": str(membership.tenant_id),
                "role": membership.role,
                **_issue_tokens(user, membership.tenant, membership.role),
            }
        )


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        from apps.accounts.serializers import RefreshSerializer

        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            claims = decode_token(serializer.validated_data["refresh_token"])
        except AuthorizationError:
            return Response({"error": "invalid_refresh_token"}, status=status.HTTP_401_UNAUTHORIZED)
        if claims.get("typ") != "refresh":
            return Response({"error": "not_refresh_token"}, status=status.HTTP_401_UNAUTHORIZED)
        user = User.objects.filter(id=claims.get("sub")).first()
        membership = _membership_for(user, claims.get("tenant_id")) if user else None
        if not user or membership is None:
            return Response({"error": "invalid_refresh_token"}, status=status.HTTP_401_UNAUTHORIZED)
        return Response(_issue_tokens(user, membership.tenant, membership.role))


class MeView(APIView):
    def get(self, request):
        memberships = [
            {"tenant_id": str(m.tenant_id), "tenant_name": m.tenant.name, "role": m.role}
            for m in Membership.objects.select_related("tenant").filter(user=request.user)
        ]
        return Response(
            {
                "user": {"id": str(request.user.id), "email": request.user.email},
                "tenant_id": str(request.tenant_id),
                "role": request.role,
                "memberships": memberships,
                "disclaimer": "Evidence-only research. Not investment advice.",
            }
        )


class VerifyView(APIView):
    """Internal: verify a JWT or API key and return tenant, role, scopes and quota."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def _internal_ok(self, request) -> bool:
        if settings.DEBUG:
            return True
        return request.headers.get("X-Internal-Token") == settings.INTERNAL_API_TOKEN

    def post(self, request):
        if not self._internal_ok(request):
            return Response(
                {"valid": False, "error": "forbidden"}, status=status.HTTP_403_FORBIDDEN
            )

        auth_header = request.headers.get("Authorization", "")
        api_key = request.headers.get("X-API-Key")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]
            try:
                claims = decode_token(token)
            except AuthorizationError:
                return Response(
                    {"valid": False, "error": "invalid_token"}, status=status.HTTP_401_UNAUTHORIZED
                )
            if claims.get("typ") != "access":
                return Response(
                    {"valid": False, "error": "not_access_token"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            user = User.objects.filter(id=claims.get("sub")).first()
            membership = _membership_for(user, claims.get("tenant_id")) if user else None
            if user is None or membership is None or not membership.tenant.is_active:
                return Response(
                    {"valid": False, "error": "invalid_membership"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            tenant = membership.tenant
            role = membership.role
            return self._ok(tenant, role, [], str(user.id))

        if api_key:
            hashed = hash_api_key(api_key)
            key = ApiKey.objects.select_related("tenant").filter(hashed_key=hashed).first()
            if key is None or key.revoked_at is not None or not key.tenant.is_active:
                return Response(
                    {"valid": False, "error": "invalid_api_key"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            key.last_used_at = timezone.now()
            key.save(update_fields=["last_used_at"])
            role = "analyst" if "query" in (key.scopes or []) else "viewer"
            return self._ok(key.tenant, role, key.scopes or [], f"key:{key.id}")

        return Response(
            {"valid": False, "error": "missing_credentials"}, status=status.HTTP_401_UNAUTHORIZED
        )

    def _ok(self, tenant, role: str, scopes: list, principal_id: str):
        quota = quota_for(tenant)
        used = used_queries(tenant)
        return Response(
            {
                "valid": True,
                "tenant_id": str(tenant.id),
                "principal_id": principal_id,
                "role": role,
                "scopes": scopes,
                "plan": tenant.plan,
                "quota": quota,
                "used": used,
                "remaining": max(quota - used, 0),
            }
        )
