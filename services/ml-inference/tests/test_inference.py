from fastapi.testclient import TestClient
from mlinference import main as service


def client() -> TestClient:
    return TestClient(service.app)


def test_health_and_ready():
    c = client()
    assert c.get("/healthz").json()["status"] == "ok"
    assert c.get("/readyz").json()["status"] == "ok"
    assert c.get("/").json()["service"] == "ml-inference"


def test_embed_returns_vectors_of_configured_dim():
    resp = client().post("/v1/embed", json={"texts": ["supply chain risk", "revenue growth"]})
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 2
    assert body["dim"] == service.settings.embedding_dim
    assert len(body["embeddings"][0]) == service.settings.embedding_dim


def test_embed_is_deterministic():
    c = client()
    first = c.post("/v1/embed", json={"texts": ["same text"]}).json()["embeddings"]
    second = c.post("/v1/embed", json={"texts": ["same text"]}).json()["embeddings"]
    assert first == second


def test_embed_rejects_empty():
    assert client().post("/v1/embed", json={"texts": []}).status_code == 422
    assert client().post("/v1/embed", json={"texts": ["   "]}).status_code == 422


def test_embed_batch_limit():
    texts = ["x"] * (service.settings.max_embed_batch + 1)
    assert client().post("/v1/embed", json={"texts": texts}).status_code == 422


def test_tag_returns_labels_and_confidences():
    resp = client().post("/v1/tag", json={"texts": ["Revenue growth was strong this quarter."]})
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 1
    assert body["model"] == service.settings.model_name
    assert body["source"] in {"registry", "heuristic"}
    tag = body["tags"][0]
    assert tag["risk_label"] in {"low", "medium", "high", "unknown"}
    assert tag["sentiment_label"] in {"negative", "neutral", "positive", "unknown"}
    assert 0.0 <= tag["risk_confidence"] <= 1.0
    assert 0.0 <= tag["sentiment_confidence"] <= 1.0


def test_tag_flags_high_risk_language():
    body = (
        client()
        .post(
            "/v1/tag",
            json={
                "texts": [
                    "The company disclosed a material weakness and an ongoing fraud investigation."
                ]
            },
        )
        .json()
    )
    assert body["tags"][0]["risk_label"] == "high"
    assert body["tags"][0]["sentiment_label"] == "negative"


def test_tag_rejects_empty_and_oversized():
    assert client().post("/v1/tag", json={"texts": []}).status_code == 422
    assert client().post("/v1/tag", json={"texts": ["   "]}).status_code == 422
    texts = ["x"] * (service.settings.max_embed_batch + 1)
    assert client().post("/v1/tag", json={"texts": texts}).status_code == 422
