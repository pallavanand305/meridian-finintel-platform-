import pytest
from fastapi.testclient import TestClient
from queryservice import main as service


@pytest.fixture
def client(seeded_container, monkeypatch):
    monkeypatch.setattr(service, "container", lambda: seeded_container)
    return TestClient(service.app)


def test_root_carries_disclaimer(client):
    body = client.get("/").json()
    assert "not investment advice" in body["disclaimer"].lower()


def test_health_and_ready(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").status_code == 200


def test_query_returns_citations(client):
    resp = client.post(
        "/v1/query",
        json={"question": "What are the supply chain risks?"},
        headers={"x-tenant-id": "tenant-a"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["insufficient_evidence"] is False
    assert body["citations"]
    assert body["claims"]
    assert "not investment advice" in body["disclaimer"].lower()
    for citation in body["citations"]:
        assert citation["chunk_id"]
        assert citation["section"]
        assert citation["char_end"] > citation["char_start"]


def test_query_insufficient_for_unrelated_question(client):
    resp = client.post(
        "/v1/query",
        json={"question": "zebra quantum xylophone"},
        headers={"x-tenant-id": "tenant-a"},
    )
    body = resp.json()
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []


def test_tenant_isolation(client):
    resp = client.post(
        "/v1/query",
        json={"question": "What are the supply chain risks?"},
        headers={"x-tenant-id": "tenant-b"},
    )
    assert resp.json()["insufficient_evidence"] is True
    companies_b = client.get("/v1/companies", headers={"x-tenant-id": "tenant-b"}).json()
    assert companies_b["count"] == 0
    assert client.get("/v1/filings/acc-1", headers={"x-tenant-id": "tenant-b"}).status_code == 404


def test_companies_and_filings(client):
    companies = client.get("/v1/companies", headers={"x-tenant-id": "tenant-a"}).json()
    assert companies["count"] == 1
    assert companies["companies"][0]["cik"] == "0000320193"
    filing = client.get("/v1/filings/acc-1", headers={"x-tenant-id": "tenant-a"})
    assert filing.status_code == 200
    assert filing.json()["filing"]["accession"] == "acc-1"


def test_feedback_accepted(client):
    resp = client.post(
        "/v1/feedback",
        json={"request_id": "r1", "rating": 1, "reason": "good citations"},
        headers={"x-tenant-id": "tenant-a"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "accepted"


def test_streaming_returns_sse(client):
    with client.stream(
        "POST",
        "/v1/query/stream",
        json={"question": "supply chain risk"},
        headers={"x-tenant-id": "tenant-a"},
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        payload = "".join(resp.iter_text())
    assert "event: token" in payload
    assert "event: done" in payload
