"""Mock billing provider interface (Stripe-ready)."""

from __future__ import annotations

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.models import Subscription
from apps.billing.serializers import SubscriptionSerializer, SubscriptionUpdateSerializer
from apps.tenants.views import membership_or_deny, require_perm
from libs.security.rbac import Permission


class SubscriptionView(APIView):
    def get(self, request):
        m = membership_or_deny(request)
        subscription, _ = Subscription.objects.get_or_create(
            tenant=m.tenant,
            defaults={"provider": "mock", "plan": m.tenant.plan, "status": "active"},
        )
        return Response(SubscriptionSerializer(subscription).data)

    def patch(self, request):
        m = require_perm(request, Permission.MANAGE_BILLING)
        serializer = SubscriptionUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = serializer.validated_data["plan"]
        subscription, _ = Subscription.objects.get_or_create(
            tenant=m.tenant,
            defaults={"provider": "mock", "plan": m.tenant.plan, "status": "active"},
        )
        subscription.plan = plan
        subscription.provider = "mock"
        subscription.save(update_fields=["plan", "provider", "updated_at"])
        m.tenant.plan = plan
        m.tenant.save(update_fields=["plan"])
        return Response(SubscriptionSerializer(subscription).data)
