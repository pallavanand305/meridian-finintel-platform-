"""Deterministic identifiers, hashing and time helpers.

Deterministic IDs let ingestion be idempotent: the same accession number plus
content produces the same chunk identifiers every run.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

# Namespace for Meridian-derived UUIDv5 identifiers.
NAMESPACE = uuid.UUID("6f1f5b3e-6a3a-5f0e-9d7c-2b8a1c4e9f10")


def utcnow() -> datetime:
    return datetime.now(UTC)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def deterministic_uuid(*parts: str) -> str:
    """Stable UUIDv5 from string parts."""
    return str(uuid.uuid5(NAMESPACE, "|".join(parts)))
