import pytest
from fastapi.testclient import TestClient
from mcpserver import main as service


class FakeUpstream:
    def __init__(self):
        self.calls = []

    async def query(self, tenant, payload):
        self.calls.append(("query", tenant, payload))
        return {
            "answer": "Apple faces supply chain risk.",
            "citations": [{"chunk_id": "c1", "accession": "acc"}],
            "insufficient_evidence": False,
            "disclaimer": "not investment advice",
        }

    async def filing(self, tenant, accession):
        return {"filing": {"accession": accession}, "disclaimer": "not investment advice"}

    async def graph(self, tenant, cik):
        return {"company": {"key": f"Company:{cik}"}, "nodes": [], "edges": []}

    async def companies(self, tenant):
        return {"companies": [], "count": 0, "disclaimer": "not investment advice"}

    async def ingest(self, tenant, payload):
        return {"filings_processed": 1, "chunks_indexed": 2}


@pytest.fixture
def fake_upstream(monkeypatch):
    fake = FakeUpstream()
    monkeypatch.setattr(service, "upstream", lambda: fake)
    return fake


@pytest.fixture
def client(fake_upstream):
    return TestClient(service.app)
