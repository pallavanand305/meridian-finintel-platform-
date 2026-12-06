"""Consume ChunkEmbedded events and enrich the knowledge graph idempotently."""

from __future__ import annotations

from typing import Any

from graphbuilder.extractors import ExtractionResult, RuleBasedExtractor
from libs.common.logging import get_logger

log = get_logger(__name__)


class GraphBuilder:
    def __init__(
        self, vector_store: Any, graph_store: Any, extractor: RuleBasedExtractor | None = None
    ) -> None:
        self.vector_store = vector_store
        self.graph_store = graph_store
        self.extractor = extractor or RuleBasedExtractor()

    async def _chunk(self, tenant_id: str, chunk_id: str):
        getter = getattr(self.vector_store, "get_chunk", None)
        if getter is None:
            return None
        return await getter(tenant_id, chunk_id)

    async def process_chunk(self, tenant_id: str, chunk_id: str) -> ExtractionResult | None:
        chunk = await self._chunk(tenant_id, chunk_id)
        if chunk is None:
            log.warning("graph_chunk_missing", tenant_id=tenant_id, chunk_id=chunk_id)
            return None
        result = self.extractor.extract(
            chunk.text,
            tenant_id=tenant_id,
            company_cik=chunk.company_cik,
            company_name=chunk.company_name or chunk.company_cik,
            chunk_id=chunk.chunk_id,
            accession=chunk.accession,
        )
        entities = [e.model_dump(mode="json") for e in result.entities]
        relations = [r.model_dump(mode="json") for r in result.relations]
        await self.graph_store.upsert_entities(tenant_id, entities)
        await self.graph_store.upsert_relations(tenant_id, relations)
        log.info(
            "graph_chunk_processed",
            tenant_id=tenant_id,
            chunk_id=chunk_id,
            entities=len(entities),
            relations=len(relations),
        )
        return result

    async def handle_event(self, event: dict[str, Any]) -> None:
        if event.get("event_type") != "ChunkEmbedded":
            return
        tenant_id = event.get("tenant_id")
        chunk_id = event.get("chunk_id")
        if not tenant_id or not chunk_id:
            return
        await self.process_chunk(tenant_id, chunk_id)

    async def rebuild(self, tenant_id: str) -> dict[str, int]:
        chunks = []
        if hasattr(self.vector_store, "iter_chunks"):
            chunks = await self.vector_store.iter_chunks(tenant_id)
        processed = 0
        for chunk in chunks:
            if await self.process_chunk(tenant_id, chunk.chunk_id) is not None:
                processed += 1
        return {"chunks": len(chunks), "processed": processed}
