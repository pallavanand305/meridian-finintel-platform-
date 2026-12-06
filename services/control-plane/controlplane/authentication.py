"""JWT authentication for DRF, with tenant and role attached to the request."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from libs.common.errors import AuthorizationError
from libs.security.auth import decode_token

User = get_user_model()


class JWTAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request) -> tuple[Any, dict] | None:
        header = request.headers.get("Authorization", "")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword:
            raise AuthenticationFailed("invalid authorization header")
        try:
            claims = decode_token(parts[1])
        except AuthorizationError as exc:
            raise AuthenticationFailed(str(exc)) from exc
        if claims.get("typ") != "access":
            raise AuthenticationFailed("not an access token")
        user = User.objects.filter(id=claims.get("sub")).first()
        if user is None or not user.is_active:
            raise AuthenticationFailed("unknown or inactive user")
        request.tenant_id = claims.get("tenant_id")
        request.role = claims.get("role")
        request.scopes = claims.get("scopes", [])
        return (user, claims)
