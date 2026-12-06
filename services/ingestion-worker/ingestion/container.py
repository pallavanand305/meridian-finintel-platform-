"""Dependency container for the ingestion worker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ingestion.fetchers.edgar import EdgarClient
from ingestion.pipelines.ingest import IngestionPipeline
from libs.common.config import Settings, get_settings
from libs.common.embedding import DeterministicEmbedder, HttpEmbeddingClient
from libs.storage.factory import (
    build_event_queue,
    build_object_store,
    build_vector_store,
)


@dataclass
class Container:
    settings: Settings
    fetcher: EdgarClient
    embedder: Any
    vector_store: Any
    object_store: Any
    queue: Any
    pipeline: IngestionPipeline


def build_container(
    settings: Settings | None = None, *, force_memory: bool | None = None
) -> Container:
    settings = settings or get_settings()
    object_store = build_object_store(settings, force_memory=force_memory)
    vector_store = build_vector_store(settings, force_memory=force_memory)
    queue = build_event_queue(settings, force_memory=force_memory)
    if force_memory or settings.environment == "test":
        embedder: Any = DeterministicEmbedder(settings.embedding_dim)
    else:
        embedder = HttpEmbeddingClient(settings.ml_inference_url, dim=settings.embedding_dim)
    fetcher = EdgarClient(settings, object_store=object_store)
    pipeline = IngestionPipeline(
        fetcher,
        embedder,
        vector_store,
        object_store,
        queue,
        settings=settings,
    )
    return Container(
        settings=settings,
        fetcher=fetcher,
        embedder=embedder,
        vector_store=vector_store,
        object_store=object_store,
        queue=queue,
        pipeline=pipeline,
    )
