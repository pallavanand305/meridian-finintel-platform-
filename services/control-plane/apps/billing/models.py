"""Stripe-ready billing models with a mock provider for local runs."""

from __future__ import annotations

import uuid

from django.db import models

from apps.tenants.models import Tenant


class Subscription(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.OneToOneField(Tenant, on_delete=models.CASCADE, related_name="subscription")
    provider = models.CharField(max_length=32, default="mock")
    plan = models.CharField(max_length=32, default="free")
    status = models.CharField(max_length=32, default="active")
    external_id = models.CharField(max_length=128, blank=True, default="")
    current_period_end = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
