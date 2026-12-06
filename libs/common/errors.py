"""Typed error hierarchy shared across services."""

from __future__ import annotations


class MeridianError(Exception):
    """Base class for all domain errors."""

    code = "meridian_error"
    http_status = 500

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict:
        return {"error": self.code, "message": self.message, "details": self.details}


class ValidationError(MeridianError):
    code = "validation_error"
    http_status = 422


class NotFoundError(MeridianError):
    code = "not_found"
    http_status = 404


class AuthorizationError(MeridianError):
    code = "authorization_error"
    http_status = 403


class TenantIsolationError(AuthorizationError):
    code = "tenant_isolation_violation"


class CitationVerificationError(MeridianError):
    code = "citation_verification_failed"
    http_status = 502


class RateLimitedError(MeridianError):
    code = "rate_limited"
    http_status = 429


class UpstreamError(MeridianError):
    code = "upstream_error"
    http_status = 502
