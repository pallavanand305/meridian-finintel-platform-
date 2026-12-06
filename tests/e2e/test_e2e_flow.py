"""Edge gateway -> query service end-to-end flow using ASGI transport.

Tests the real gateway and query FastAPI apps in one process, with only the
control-plane verification hop faked (that hop has its own tests).
"""

from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient
from gateway import main as gateway
from queryservice import main as query_service
from queryservice.container import build_container

from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import Chunk, FilingType
from libs.security.auth import create_access_token, decode_token

TENANT = "e2e-tenant"


class EdgeUpstream:
    def __init__(self):
        self.transport = httpx.ASGITransport(app=query_service.app)

    async def verify(self, authorization, api_key):
        if not authorization:
            return None
        claims = decode_token(authorization.removeprefix("Bearer ").strip())
        return {
            "tenant_id": claims["tenant_id"],
            "role": claims["role"],
            "scopes": claims.get("scopes", []),
            "quota": 1000,
            "used": 1,
            "remaining": 999,
            "principal_id": claims["sub"],
        }

    async def forward(self, method, path, *, json=None, headers=None):
        async with httpx.AsyncClient(
            transport=self.transport, base_url="http://query-service"
        ) as client:
            return await client.request(method, path, json=json, headers=headers)

    async def stream(self, *args, **kwargs):
        raise NotImplementedError

    async def ingest(self, payload, headers):
        raise NotImplementedError

    async def record_usage(self, tenant_id, kind="query", quantity=1):
        return None


@pytest.fixture
def edge(monkeypatch):
    container = build_container(force_memory=True)
    embedder = DeterministicEmbedder(container.settings.embedding_dim)
    text = "Apple Inc. faces significant supply chain risk and component shortages in China."
    chunk = Chunk(
        chunk_id="e2e-c1",
        tenant_id=TENANT,
        company_cik="320193",
        company_name="Apple Inc.",
        accession="e2e-acc",
        filing_type=FilingType.TEN_K,
        filing_date=date(2024, 1, 1),
        section="Item 1A Risk Factors",
        text=text,
        char_start=0,
        char_end=len(text),
        text_hash="h",
        embedding=embedder.embed([text])[0],
    )
    container.vector_store._chunks[chunk.chunk_id] = chunk
    container.vector_store._embeddings[chunk.chunk_id] = chunk.embedding
    container.vector_store._by_tenant[TENANT].add(chunk.chunk_id)
    container.vector_store._by_accession[f"{TENANT}:{chunk.accession}"].add(chunk.chunk_id)
    query_service._container = container
    gateway._cache = None
    gateway._upstream = None
    monkeypatch.setattr(gateway, "upstream", lambda: EdgeUpstream())
    return TestClient(gateway.app)


def test_gateway_to_query_with_real_jwt(edge):
    token = create_access_token("analyst-1", tenant_id=TENANT, role="analyst", scopes=["query"])
    response = edge.post(
        "/v1/query",
        json={"question": "What supply chain risks does Apple face?", "top_k": 5},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is False
    assert body["citations"]
    assert body["citations"][0]["accession"] == "e2e-acc"
    assert "investment advice" in body["disclaimer"]
    assert response.headers["X-Request-ID"]


def test_gateway_rejects_missing_jwt(edge):
    assert edge.post("/v1/query", json={"question": "risks"}).status_code == 401
