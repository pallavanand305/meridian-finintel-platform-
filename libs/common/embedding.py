"""Deterministic, dependency-free embedding stand-in.

Local/test runs use this behind the same interface as the real BGE model served
by ``ml-inference``. It is a hashed bag-of-tokens projection: deterministic,
fast, and good enough to exercise retrieval end-to-end without downloading a
model. Production uses ml-inference (sentence-transformers BGE-small).
"""

from __future__ import annotations

import hashlib
import math
import re

_TOKEN = re.compile(r"[a-z0-9]+")


class DeterministicEmbedder:
    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _TOKEN.findall(text.lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0:
            return vec
        return [v / norm for v in vec]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    async def aembed(self, texts: list[str]) -> list[list[float]]:
        return self.embed(texts)


class HttpEmbeddingClient:
    """Calls ml-inference ``POST /v1/embed``. Falls back to deterministic on error."""

    def __init__(self, base_url: str, *, dim: int = 384, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.fallback = DeterministicEmbedder(dim)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            import httpx

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(f"{self.base_url}/v1/embed", json={"texts": texts})
                resp.raise_for_status()
                return resp.json()["embeddings"]
        except Exception:
            return self.fallback.embed(texts)

    async def aembed(self, texts: list[str]) -> list[list[float]]:
        return await self.embed(texts)
