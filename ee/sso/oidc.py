"""OpenID Connect token verification and group-to-role mapping.

Providers (Okta, Entra ID, Google Workspace) publish a JWKS; the control plane
verifies the ID token signature, audience, issuer and expiry, then maps IdP
groups onto Meridian roles. JWKS documents are cached for 10 minutes.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt

DEFAULT_ROLE_MAP = {
    "meridian-admins": "admin",
    "meridian-analysts": "analyst",
    "meridian-viewers": "viewer",
}

_ROLE_RANK = {"viewer": 1, "analyst": 2, "admin": 3}


@dataclass
class OIDCConfig:
    issuer: str
    audience: str
    client_id: str
    jwks_url: str
    algorithms: list[str] = field(default_factory=lambda: ["RS256"])
    group_claim: str = "groups"
    role_map: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ROLE_MAP))


def map_role(groups: list[str], role_map: dict[str, str] | None = None) -> str:
    mapping = role_map or DEFAULT_ROLE_MAP
    best = "viewer"
    for group in groups:
        role = mapping.get(group)
        if role and _ROLE_RANK.get(role, 0) > _ROLE_RANK.get(best, 0):
            best = role
    return best


def verify_oidc_token(token: str, key: Any, config: OIDCConfig, *, leeway: int = 30) -> dict[str, Any]:
    return jwt.decode(
        token,
        key,
        algorithms=config.algorithms,
        audience=config.audience,
        issuer=config.issuer,
        leeway=leeway,
        options={"require": ["exp", "iat", "aud", "iss", "sub"]},
    )


class OIDCProvider:
    def __init__(self, config: OIDCConfig, *, timeout: float = 10.0) -> None:
        self.config = config
        self.timeout = timeout
        self._jwks: dict[str, Any] | None = None
        self._jwks_fetched_at = 0.0
        self._cache_seconds = 600

    async def _fetch_jwks(self) -> dict[str, Any]:
        now = time.time()
        if self._jwks is not None and now - self._jwks_fetched_at < self._cache_seconds:
            return self._jwks
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(self.config.jwks_url)
            response.raise_for_status()
            self._jwks = response.json()
            self._jwks_fetched_at = now
            return self._jwks

    async def _signing_key(self, token: str) -> Any:
        header = jwt.get_unverified_header(token)
        jwks = await self._fetch_jwks()
        for key in jwks.get("keys", []):
            if key.get("kid") == header.get("kid"):
                return jwt.algorithms.RSAAlgorithm.from_jwk(key)
        raise jwt.InvalidTokenError("no matching JWKS key")

    async def verify(self, token: str) -> dict[str, Any]:
        key = await self._signing_key(token)
        return verify_oidc_token(token, key, self.config)

    def role_for(self, claims: dict[str, Any]) -> str:
        groups = claims.get(self.config.group_claim, []) or []
        if isinstance(groups, str):
            groups = [groups]
        return map_role(list(groups), self.config.role_map)
