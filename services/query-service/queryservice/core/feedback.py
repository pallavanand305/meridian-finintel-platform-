"""Feedback capture (Phase 2 persists this to Postgres)."""

from __future__ import annotations

from datetime import datetime

from libs.common.ids import utcnow
from libs.schemas.models import FeedbackRecord


class InMemoryFeedbackRepository:
    def __init__(self) -> None:
        self._records: list[FeedbackRecord] = []

    async def add(self, record: FeedbackRecord) -> FeedbackRecord:
        stored = record.model_copy(update={"created_at": utcnow()})
        self._records.append(stored)
        return stored

    async def list_for_tenant(self, tenant_id: str) -> list[FeedbackRecord]:
        return [r for r in self._records if r.tenant_id == tenant_id]

    async def count(self, tenant_id: str) -> int:
        return sum(1 for r in self._records if r.tenant_id == tenant_id)

    @property
    def all(self) -> list[FeedbackRecord]:
        return list(self._records)


__all__ = ["InMemoryFeedbackRepository", "FeedbackRecord", "datetime"]
