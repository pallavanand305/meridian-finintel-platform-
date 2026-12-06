"""Dependency container for the query service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from libs.common.config import Settings, get_settings
from libs.common.embedding import DeterministicEmbedder, HttpEmbeddingClient
from libs.storage.factory import (
    build_cache,
    build_graph_store,
    build_vector_store,
)
from queryservice.core.answer import AnswerService
from queryservice.core.feedback import InMemoryFeedbackRepository
from queryservice.core.llm import get_llm
from queryservice.core.retrieval import RetrievalPipeline


@dataclass
class QueryContainer:
    settings: Settings
    embedder: Any
    vector_store: Any
    graph_store: Any
    cache: Any
    llm: Any
    retrieval: RetrievalPipeline
    answer_service: AnswerService
    feedback: InMemoryFeedbackRepository


def build_container(
    settings: Settings | None = None, *, force_memory: bool | None = None
) -> QueryContainer:
    settings = settings or get_settings()
    memory = force_memory if force_memory is not None else settings.environment == "test"
    if memory:
        embedder: Any = DeterministicEmbedder(settings.embedding_dim)
    else:
        embedder = HttpEmbeddingClient(settings.ml_inference_url, dim=settings.embedding_dim)
    vector_store = build_vector_store(settings, force_memory=memory)
    graph_store = build_graph_store(settings, force_memory=memory)
    cache = build_cache(settings, force_memory=memory)
    llm = get_llm(settings)
    retrieval = RetrievalPipeline(vector_store, embedder, graph_store=graph_store)
    answer_service = AnswerService(retrieval, llm, cache, settings=settings)
    return QueryContainer(
        settings=settings,
        embedder=embedder,
        vector_store=vector_store,
        graph_store=graph_store,
        cache=cache,
        llm=llm,
        retrieval=retrieval,
        answer_service=answer_service,
        feedback=InMemoryFeedbackRepository(),
    )
