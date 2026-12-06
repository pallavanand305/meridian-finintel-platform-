import httpx
import pytest
from fastapi.testclient import TestClient
from gateway import main as service
from gw_helpers import verify


class FakeUpstream:
    def __init__(self, verify_result=None):
        self.verify_result = verify_result
        self.forwarded = []
        self.usage = []
        self.ingested = []

    async def verify(self, authorization, api_key):
        if not (authorization or api_key):
            return None
        return self.verify_result

    async def forward(self, method, path, *, json=None, headers=None):
        self.forwarded.append({"method": method, "path": path, "headers": headers, "json": json})
        return httpx.Response(
            200,
            json={
                "answer": "evidence",
                "citations": [],
                "insufficient_evidence": False,
                "disclaimer": "not investment advice",
            },
        )

    async def stream(self, method, path, *, json=None, headers=None):
        self.forwarded.append({"method": method, "path": path, "headers": headers, "json": json})

        class Response:
            status_code = 200
            headers = {"content-type": "text/event-stream"}

            async def aiter_raw(self):
                yield b"event: token\ndata: {}\n\n"
                yield b"event: done\ndata: {}\n\n"

            async def aclose(self):
                return None

        return Response()

    async def ingest(self, payload, headers):
        self.ingested.append({"payload": payload, "headers": headers})
        return httpx.Response(200, json={"filings_processed": 1, "chunks_indexed": 5})

    async def record_usage(self, tenant_id, kind="query", quantity=1):
        self.usage.append({"tenant_id": tenant_id, "kind": kind})


@pytest.fixture
def fake_upstream():
    return FakeUpstream(verify_result=verify())


@pytest.fixture
def client(fake_upstream, monkeypatch):
    service._cache = None
    service._upstream = None
    monkeypatch.setattr(service, "upstream", lambda: fake_upstream)
    monkeypatch.setattr(service.settings, "gateway_rate_limit_per_minute", 120)
    return TestClient(service.app)


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-token"}
