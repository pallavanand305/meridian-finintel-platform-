"""Versioned event contracts shared by all services.

Every event carries ``schema_version`` so consumers can evolve safely while the
queue provides at-least-once delivery with a dead-letter queue.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from libs.common.ids import deterministic_uuid, utcnow


class EventType(StrEnum):
    INGESTION_REQUESTED = "IngestionRequested"
    FILING_INGESTED = "FilingIngested"
    CHUNK_EMBEDDED = "ChunkEmbedded"
    ENTITY_EXTRACTED = "EntityExtracted"
    QUERY_ANSWERED = "QueryAnswered"


class BaseEvent(BaseModel):
    schema_version: str = "1.0"
    event_type: EventType
    tenant_id: str
    request_id: str = Field(
        default_factory=lambda: deterministic_uuid("event", str(utcnow().timestamp()))
    )
    occurred_at: datetime = Field(default_factory=utcnow)

    def envelope(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class IngestionRequested(BaseEvent):
    event_type: EventType = EventType.INGESTION_REQUESTED
    cik: str
    ticker: str | None = None
    filing_types: list[str] = Field(default_factory=lambda: ["10-K"])
    limit: int = 1
    job_id: str | None = None


class FilingIngested(BaseEvent):
    event_type: EventType = EventType.FILING_INGESTED
    cik: str
    accession: str
    filing_type: str
    filing_date: date
    content_hash: str
    raw_s3_key: str
    parsed_s3_key: str | None = None
    sections: list[str] = Field(default_factory=list)
    chunk_count: int = 0


class ChunkEmbedded(BaseEvent):
    event_type: EventType = EventType.CHUNK_EMBEDDED
    chunk_id: str
    cik: str
    accession: str
    section: str
    filing_type: str
    text_hash: str
    embedding_model: str = "bge-small-en-v1.5"
    embedding_dim: int = 384


class EntityExtracted(BaseEvent):
    event_type: EventType = EventType.ENTITY_EXTRACTED
    chunk_id: str
    accession: str
    cik: str
    entities: list[dict[str, Any]] = Field(default_factory=list)
    relations: list[dict[str, Any]] = Field(default_factory=list)


class QueryAnswered(BaseEvent):
    event_type: EventType = EventType.QUERY_ANSWERED
    query_id: str
    question: str
    citation_count: int = 0
    insufficient_evidence: bool = False
    latency_ms: int = 0


EVENT_MODELS: dict[EventType, type[BaseEvent]] = {
    EventType.INGESTION_REQUESTED: IngestionRequested,
    EventType.FILING_INGESTED: FilingIngested,
    EventType.CHUNK_EMBEDDED: ChunkEmbedded,
    EventType.ENTITY_EXTRACTED: EntityExtracted,
    EventType.QUERY_ANSWERED: QueryAnswered,
}


def parse_event(data: dict[str, Any]) -> BaseEvent:
    event_type = EventType(data["event_type"])
    return EVENT_MODELS[event_type].model_validate(data)
