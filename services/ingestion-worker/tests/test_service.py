from fastapi.testclient import TestClient
from ingestion import service


def test_health_endpoints():
    client = TestClient(service.app)
    assert client.get("/healthz").json()["status"] == "ok"
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["checks"]["config"] == "ok"
