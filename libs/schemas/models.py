"""Shared Pydantic v2 API and domain models."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FilingType(StrEnum):
    TEN_K = "10-K"
    TEN_Q = "10-Q"
    EIGHT_K = "8-K"
    OTHER = "other"


class RiskLabel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNKNOWN = "unknown"


class SentimentLabel(StrEnum):
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    POSITIVE = "positive"
    UNKNOWN = "unknown"


class HealthStatus(BaseModel):
    status: str = "ok"
    service: str
    version: str = "0.1.0"
    checks: dict[str, str] = Field(default_factory=dict)


class Company(BaseModel):
    cik: str
    ticker: str | None = None
    name: str
    sic: str | None = None
    fye: str | None = None


class FilingSummary(BaseModel):
    accession: str
    cik: str
    company_name: str | None = None
    filing_type: FilingType = FilingType.OTHER
    filing_date: date
    period_of_report: date | None = None
    primary_document: str | None = None
    source_url: str | None = None


class Chunk(BaseModel):
    model_config = ConfigDict(extra="ignore")

    chunk_id: str
    tenant_id: str
    company_cik: str
    company_name: str | None = None
    accession: str
    filing_type: FilingType = FilingType.OTHER
    filing_date: date
    section: str = "unknown"
    text: str
    char_start: int = 0
    char_end: int = 0
    text_hash: str
    chunk_index: int = 0
    risk_label: RiskLabel = RiskLabel.UNKNOWN
    sentiment_label: SentimentLabel = SentimentLabel.UNKNOWN
    risk_confidence: float | None = None
    sentiment_confidence: float | None = None
    embedding: list[float] | None = None
    source_url: str | None = None


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float = 0.0
    retrieval_source: str = "dense"


class Citation(BaseModel):
    chunk_id: str
    accession: str
    company_cik: str
    section: str
    char_start: int
    char_end: int
    quote: str = ""


class Claim(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)


class QueryFilters(BaseModel):
    company_ciks: list[str] = Field(default_factory=list)
    tickers: list[str] = Field(default_factory=list)
    filing_types: list[FilingType] = Field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None
    sections: list[str] = Field(default_factory=list)

    @field_validator("company_ciks", "tickers", mode="before")
    @classmethod
    def _upper_tickers(cls, v):  # noqa: ANN001
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        return v


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    filters: QueryFilters = Field(default_factory=QueryFilters)
    top_k: int = Field(default=8, ge=1, le=50)
    stream: bool = False


class AnswerWithCitations(BaseModel):
    request_id: str
    question: str
    answer: str
    claims: list[Claim] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False
    model: str = "stub-deterministic"
    latency_ms: int = 0
    disclaimer: str = (
        "This is evidence-only research output generated from public filings. "
        "It is not investment advice and does not recommend buying or selling any security."
    )


class FeedbackRequest(BaseModel):
    request_id: str
    rating: int = Field(ge=-1, le=1)
    reason: str | None = Field(default=None, max_length=1000)
    comment: str | None = Field(default=None, max_length=4000)


class IngestRequest(BaseModel):
    ticker: str | None = None
    cik: str | None = None
    filing_types: list[FilingType] = Field(default_factory=lambda: [FilingType.TEN_K])
    limit: int = Field(default=1, ge=1, le=25)

    @field_validator("ticker")
    @classmethod
    def _upper(cls, v):  # noqa: ANN001
        return v.upper() if isinstance(v, str) else v


class IngestResult(BaseModel):
    ticker: str | None = None
    cik: str
    company_name: str
    filings_processed: int
    chunks_indexed: int
    duplicates_skipped: int
    errors: list[str] = Field(default_factory=list)


class SearchHit(BaseModel):
    chunk: Chunk
    score: float


class GraphView(BaseModel):
    company: Company | None = None
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class FeedbackRecord(BaseModel):
    request_id: str
    tenant_id: str
    rating: int
    reason: str | None = None
    created_at: datetime | None = None
