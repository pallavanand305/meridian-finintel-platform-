from gateway import main as service
from gw_helpers import verify


def test_requires_credentials(client):
    assert client.post("/v1/query", json={"question": "x"}).status_code == 401


def test_invalid_credentials(client, fake_upstream):
    fake_upstream.verify_result = None
    resp = client.post("/v1/query", json={"question": "x"}, headers={"Authorization": "Bearer bad"})
    assert resp.status_code == 401


def test_health(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").status_code == 200


def test_query_routes_with_tenant_context(client, fake_upstream, auth_headers):
    resp = client.post("/v1/query", json={"question": "risks?"}, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["answer"] == "evidence"
    forwarded = fake_upstream.forwarded[-1]
    assert forwarded["path"] == "/v1/query"
    assert forwarded["headers"]["X-Tenant-Id"] == "tenant-a"
    assert fake_upstream.usage[-1]["tenant_id"] == "tenant-a"
    assert resp.headers["X-Request-ID"]


def test_ingest_permission_enforced(client, fake_upstream, auth_headers):
    fake_upstream.verify_result = verify(role="viewer")
    denied = client.post("/v1/ingest", json={"ticker": "AAPL"}, headers=auth_headers)
    assert denied.status_code == 403

    fake_upstream.verify_result = verify(role="analyst")
    allowed = client.post("/v1/ingest", json={"ticker": "AAPL"}, headers=auth_headers)
    assert allowed.status_code == 200
    assert fake_upstream.ingested


def test_quota_exceeded(client, fake_upstream, auth_headers):
    fake_upstream.verify_result = verify(remaining=0)
    resp = client.post("/v1/query", json={"question": "x"}, headers=auth_headers)
    assert resp.status_code == 429


def test_rate_limit(client, fake_upstream, auth_headers, monkeypatch):
    monkeypatch.setattr(service.settings, "gateway_rate_limit_per_minute", 1)
    first = client.post("/v1/query", json={"question": "a"}, headers=auth_headers)
    second = client.post("/v1/query", json={"question": "b"}, headers=auth_headers)
    assert first.status_code == 200
    assert second.status_code == 429


def test_stream_passthrough(client, auth_headers):
    with client.stream(
        "POST", "/v1/query/stream", json={"question": "risks"}, headers=auth_headers
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body = "".join(resp.iter_text())
    assert "event: done" in body


def test_companies_filings_feedback(client, auth_headers):
    assert client.get("/v1/companies", headers=auth_headers).status_code == 200
    assert client.get("/v1/filings/acc-1", headers=auth_headers).status_code == 200
    assert (
        client.post(
            "/v1/feedback", json={"request_id": "r", "rating": 1}, headers=auth_headers
        ).status_code
        == 200
    )


def test_input_size_limit(client, auth_headers):
    big = "x" * 1_000_001
    resp = client.post(
        "/v1/query",
        content=big,
        headers={**auth_headers, "content-type": "application/json"},
    )
    assert resp.status_code == 413
