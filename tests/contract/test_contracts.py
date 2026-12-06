from datetime import date

import pytest
from fastapi.testclient import TestClient

from libs.schemas.events import (
    ChunkEmbedded,
    EntityExtracted,
    FilingIngested,
    IngestionRequested,
    QueryAnswered,
    parse_event,
)
from libs.security.auth import create_access_token, decode_token


@pytest.mark.parametrize(
    "event",
    [
        IngestionRequested(tenant_id="t", cik="1", ticker="AAPL"),
        FilingIngested(
            tenant_id="t",
            cik="1",
            accession="acc",
            filing_type="10-K",
            filing_date=date(2024, 1, 1),
            content_hash="h",
            raw_s3_key="raw/acc",
        ),
        ChunkEmbedded(
            tenant_id="t",
            chunk_id="c1",
            cik="1",
            accession="acc",
            section="Item 1A Risk Factors",
            filing_type="10-K",
            text_hash="h",
        ),
        EntityExtracted(tenant_id="t", chunk_id="c1", accession="acc", cik="1"),
        QueryAnswered(tenant_id="t", query_id="q1", question="risks?"),
    ],
)
def test_event_roundtrip_keeps_schema_version(event):
    envelope = event.envelope()
    assert envelope["schema_version"] == "1.0"
    parsed = parse_event(envelope)
    assert parsed.event_type == event.event_type
    assert parsed.tenant_id == "t"


def test_query_service_openapi_contract():
    from queryservice import main as query_service

    schema = TestClient(query_service.app).get("/openapi.json").json()
    paths = schema["paths"]
    for path in [
        "/v1/query",
        "/v1/query/stream",
        "/v1/companies",
        "/v1/filings/{accession}",
        "/v1/graph/{cik}",
        "/v1/feedback",
    ]:
        assert path in paths
    answer_schema = schema["components"]["schemas"]["AnswerWithCitations"]
    assert {"citations", "disclaimer", "insufficient_evidence"} <= set(answer_schema["properties"])
    assert {"request_id", "question", "answer"} <= set(answer_schema["required"])


def test_gateway_openapi_contract():
    from gateway import main as gateway

    paths = TestClient(gateway.app).get("/openapi.json").json()["paths"]
    for path in ["/v1/query", "/v1/query/stream", "/v1/companies", "/v1/graph/{cik}", "/v1/ingest"]:
        assert path in paths


def test_access_token_contract():
    token = create_access_token("user-1", tenant_id="tenant-a", role="analyst", scopes=["query"])
    claims = decode_token(token)
    assert claims["tenant_id"] == "tenant-a"
    assert claims["role"] == "analyst"
    assert claims["typ"] == "access"
    assert claims["exp"] > claims["iat"]
