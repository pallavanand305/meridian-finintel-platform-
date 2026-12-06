"""Seed a demo tenant, user and API key (idempotent).

Usage: python manage.py seed_demo --email demo@example.com --slug demo
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.tenants.models import ApiKey, Membership, Tenant
from libs.security.auth import generate_api_key


class Command(BaseCommand):
    help = "Create or reuse a demo tenant, owner user and API key."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="demo@meridian.local")
        parser.add_argument("--slug", default="demo")
        parser.add_argument("--name", default="Demo Research")
        parser.add_argument("--rotate-key", action="store_true")

    def handle(self, *args, **options):
        tenant, _ = Tenant.objects.get_or_create(
            slug=options["slug"], defaults={"name": options["name"]}
        )
        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(
            username=options["email"], defaults={"email": options["email"]}
        )
        if created:
            user.set_unusable_password()
            user.save()
        Membership.objects.get_or_create(tenant=tenant, user=user, defaults={"role": "owner"})

        existing = tenant.api_keys.filter(name="demo", revoked_at__isnull=True).first()
        if existing and not options["rotate_key"]:
            self.stdout.write(
                self.style.WARNING(
                    f"API key already exists for tenant {tenant.slug}; use --rotate-key to issue a new one"
                )
            )
            return

        if existing:
            from django.utils import timezone

            existing.revoked_at = timezone.now()
            existing.save(update_fields=["revoked_at"])

        raw, hashed = generate_api_key()
        ApiKey.objects.create(
            tenant=tenant,
            name="demo",
            prefix=raw[:12],
            hashed_key=hashed,
            scopes=["query", "ingest"],
            created_by=user,
        )
        self.stdout.write(self.style.SUCCESS(f"tenant={tenant.slug} user={user.username}"))
        self.stdout.write(self.style.SUCCESS(f"api_key={raw}  # shown once; store securely"))
