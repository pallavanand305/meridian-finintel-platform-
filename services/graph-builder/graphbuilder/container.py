"""Dependency container for graph-builder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from graphbuilder.builder import GraphBuilder
from libs.common.config import Settings, get_settings
from libs.storage.factory import (
    build_event_queue,
    build_graph_store,
    build_vector_store,
)


@dataclass
class GraphContainer:
    settings: Settings
    vector_store: Any
    graph_store: Any
    queue: Any
    builder: GraphBuilder


def build_container(
    settings: Settings | None = None, *, force_memory: bool | None = None
) -> GraphContainer:
    settings = settings or get_settings()
    vector_store = build_vector_store(settings, force_memory=force_memory)
    graph_store = build_graph_store(settings, force_memory=force_memory)
    queue = build_event_queue(settings, force_memory=force_memory)
    return GraphContainer(
        settings=settings,
        vector_store=vector_store,
        graph_store=graph_store,
        queue=queue,
        builder=GraphBuilder(vector_store, graph_store),
    )
