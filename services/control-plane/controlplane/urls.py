from apps.accounts.views import (
    HealthView,
    LoginView,
    MeView,
    ReadyView,
    RefreshView,
    SignupView,
    VerifyView,
)
from apps.audit.views import AuditListView
from apps.billing.views import SubscriptionView
from apps.tenants.views import (
    ApiKeyDetailView,
    ApiKeyListCreateView,
    FeedbackCreateView,
    IngestionJobListCreateView,
    MemberDetailView,
    MemberListCreateView,
    TenantView,
    UsageRecordCreateView,
    UsageView,
)
from django.urls import path

from controlplane.metrics import metrics_view

urlpatterns = [
    path("healthz", HealthView.as_view()),
    path("readyz", ReadyView.as_view()),
    path("metrics", metrics_view, name="metrics"),
    # auth
    path("api/v1/auth/signup", SignupView.as_view()),
    path("api/v1/auth/login", LoginView.as_view()),
    path("api/v1/auth/refresh", RefreshView.as_view()),
    path("api/v1/auth/me", MeView.as_view()),
    path("api/v1/auth/verify", VerifyView.as_view()),
    # tenant / members
    path("api/v1/tenants/current", TenantView.as_view()),
    path("api/v1/members", MemberListCreateView.as_view()),
    path("api/v1/members/<uuid:membership_id>", MemberDetailView.as_view()),
    # api keys
    path("api/v1/api-keys", ApiKeyListCreateView.as_view()),
    path("api/v1/api-keys/<uuid:key_id>", ApiKeyDetailView.as_view()),
    # usage / billing
    path("api/v1/usage", UsageView.as_view()),
    path("api/v1/usage/record", UsageRecordCreateView.as_view()),
    path("api/v1/billing/subscription", SubscriptionView.as_view()),
    # ingestion
    path("api/v1/ingestion-jobs", IngestionJobListCreateView.as_view()),
    # feedback
    path("api/v1/feedback", FeedbackCreateView.as_view()),
    # audit
    path("api/v1/audit", AuditListView.as_view()),
]
