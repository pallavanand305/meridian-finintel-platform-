from datetime import date

import pytest

from libs.schemas.events import (
    ChunkEmbedded,
    FilingIngested,
    IngestionRequested,
    parse_event,
)
from libs.schemas.models import (
    AnswerWithCitations,
    Chunk,
    QueryRequest,
    RetrievedChunk,
)


def test_query_request_validation():
    req = QueryRequest(question="What are the main risk factors?")
    assert req.top_k == 8
    with pytest.raises(ValueError):
        QueryRequest(question="")
    with pytest.raises(ValueError):
        QueryRequest(question="x", top_k=999)


def test_answer_has_disclaimer():
    answer = AnswerWithCitations(request_id="r", question="q", answer="a")
    assert "not investment advice" in answer.disclaimer.lower()


def test_event_versioning_and_parse():
    event = IngestionRequested(tenant_id="t1", cik="0000320193", ticker="AAPL")
    assert event.schema_version == "1.0"
    parsed = parse_event(event.envelope())
    assert parsed.event_type == event.event_type
    assert parsed.tenant_id == "t1"


def test_filing_ingested_event():
    event = FilingIngested(
        tenant_id="t1",
        cik="1",
        accession="a",
        filing_type="10-K",
        filing_date=date(2024, 1, 1),
        content_hash="h",
        raw_s3_key="raw/1/a/doc",
    )
    assert event.envelope()["filing_date"] == "2024-01-01"


def test_chunk_and_retrieved_roundtrip():
    chunk = Chunk(
        chunk_id="c",
        tenant_id="t",
        company_cik="1",
        accession="a",
        filing_date=date(2024, 1, 1),
        text="risk",
        text_hash="h",
    )
    rc = RetrievedChunk(chunk=chunk, score=0.5)
    assert rc.chunk.text == "risk"
    assert (
        ChunkEmbedded(
            tenant_id="t",
            chunk_id="c",
            cik="1",
            accession="a",
            section="s",
            filing_type="10-K",
            text_hash="h",
        ).schema_version
        == "1.0"
    )
