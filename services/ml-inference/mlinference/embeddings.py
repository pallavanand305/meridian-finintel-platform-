"""Embedding backend: sentence-transformers in production, deterministic in tests.

The deterministic backend uses the same dimension as the production model so
local runs exercise the identical vector-store contract without a model download.
"""

from __future__ import annotations

import threading
from typing import Any

from libs.common.config import Settings, get_settings
from libs.common.embedding import DeterministicEmbedder
from libs.common.logging import get_logger

log = get_logger(__name__)


class EmbeddingBackend:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model: Any = None
        self._lock = threading.Lock()
        self._fallback = DeterministicEmbedder(self.settings.embedding_dim)

    @property
    def model_name(self) -> str:
        return self.settings.embedding_model

    def _load(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self.settings.embedding_model)
                    self._model.eval()
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.settings.environment == "test":
            return self._fallback.embed(texts)
        try:
            model = self._load()
            vectors = model.encode(
                texts, normalize_embeddings=True, batch_size=self.settings.max_embed_batch
            )
            return [list(map(float, vector)) for vector in vectors]
        except Exception as exc:  # noqa: BLE001 - degrade to deterministic embeddings
            log.warning("embedding_model_failed", error=str(exc))
            return self._fallback.embed(texts)

    def ready(self) -> bool:
        if self.settings.environment == "test":
            return True
        try:
            self._load()
            return True
        except Exception:  # noqa: BLE001
            return False
