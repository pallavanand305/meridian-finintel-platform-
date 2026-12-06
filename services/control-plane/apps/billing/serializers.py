from rest_framework import serializers

from apps.billing.models import Subscription


class SubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = [
            "id",
            "provider",
            "plan",
            "status",
            "external_id",
            "current_period_end",
            "created_at",
            "updated_at",
        ]


class SubscriptionUpdateSerializer(serializers.Serializer):
    plan = serializers.ChoiceField(choices=["free", "pro", "enterprise"])
