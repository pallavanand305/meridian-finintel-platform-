"""FastAPI ML inference service."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from libs.common.config import get_settings
from libs.common.logging import configure_logging
from libs.common.metrics import instrument_metrics
from libs.common.tracing import instrument_app, setup_tracing
from mlinference.embeddings import EmbeddingBackend

configure_logging("ml-inference")
setup_tracing("ml-inference")
settings = get_settings()
backend = EmbeddingBackend(settings)

app = FastAPI(title="Meridian ML Inference", version="0.1.0")
instrument_app(app)
instrument_metrics(app, "ml-inference")


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=settings.max_embed_batch)
    normalize: bool = True


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]
    model: str
    dim: int
    count: int


@app.get("/")
async def root() -> dict[str, Any]:
    return {"service": "ml-inference", "model": backend.model_name, "dim": settings.embedding_dim}


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"status": "ok", "service": "ml-inference", "version": "0.1.0"}


@app.get("/readyz")
async def readyz() -> dict[str, Any]:
    ready = backend.ready()
    return {
        "status": "ok" if ready else "degraded",
        "service": "ml-inference",
        "checks": {"embedding_backend": "ok" if ready else "unavailable"},
    }


@app.post("/v1/embed", response_model=EmbedResponse)
async def embed(request: EmbedRequest) -> EmbedResponse:
    texts = [t for t in request.texts if t.strip()]
    if not texts:
        raise HTTPException(status_code=422, detail="no non-empty texts supplied")
    vectors = backend.embed(texts)
    return EmbedResponse(
        embeddings=vectors,
        model=backend.model_name,
        dim=len(vectors[0]) if vectors else settings.embedding_dim,
        count=len(vectors),
    )
