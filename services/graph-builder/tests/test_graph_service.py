from fastapi.testclient import TestClient
from graphbuilder import service


def _client(monkeypatch):
    container = service.build_container(service.settings, force_memory=True)
    service._container = container
    return TestClient(service.app), container


def test_health(monkeypatch):
    client, _ = _client(monkeypatch)
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").json()["status"] == "ok"


async def test_graph_endpoint(monkeypatch):
    client, container = _client(monkeypatch)
    await container.graph_store.upsert_entities(
        service.settings.default_tenant_id,
        [
            {
                "key": "Company:1",
                "type": "Company",
                "name": "Acme",
                "properties": {"cik": "1"},
                "provenance": [],
            }
        ],
    )
    resp = client.get(f"/v1/graph/1?tenant_id={service.settings.default_tenant_id}")
    assert resp.status_code == 200
    assert resp.json()["company"]["name"] == "Acme"
    assert "disclaimer" in resp.json()


def test_graph_not_found(monkeypatch):
    client, _ = _client(monkeypatch)
    assert client.get("/v1/graph/does-not-exist").status_code == 404
