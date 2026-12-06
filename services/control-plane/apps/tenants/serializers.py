from rest_framework import serializers

from apps.tenants.models import ApiKey, IngestionJob, Membership, Tenant


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ["id", "name", "slug", "plan", "is_active", "created_at"]


class MembershipSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "user_id", "email", "role", "created_at"]


class MemberCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Membership.ROLES)


class MemberUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Membership.ROLES)


class ApiKeySerializer(serializers.ModelSerializer):
    active = serializers.BooleanField(source="is_active", read_only=True)

    class Meta:
        model = ApiKey
        fields = [
            "id",
            "name",
            "prefix",
            "scopes",
            "active",
            "created_at",
            "last_used_at",
            "revoked_at",
        ]


class ApiKeyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    scopes = serializers.ListField(
        child=serializers.CharField(), required=False, default=lambda: ["query"]
    )


class IngestionJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionJob
        fields = [
            "id",
            "ticker",
            "cik",
            "filing_types",
            "status",
            "result",
            "created_at",
            "updated_at",
        ]


class IngestionJobCreateSerializer(serializers.Serializer):
    ticker = serializers.CharField(required=False, max_length=16)
    cik = serializers.CharField(required=False, max_length=16)
    filing_types = serializers.ListField(
        child=serializers.CharField(), required=False, default=lambda: ["10-K"]
    )
    limit = serializers.IntegerField(required=False, default=1, min_value=1, max_value=25)

    def validate(self, attrs):
        if not attrs.get("ticker") and not attrs.get("cik"):
            raise serializers.ValidationError("ticker or cik is required")
        return attrs


class FeedbackSerializer(serializers.Serializer):
    request_id = serializers.CharField(max_length=128)
    rating = serializers.IntegerField(min_value=-1, max_value=1)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
