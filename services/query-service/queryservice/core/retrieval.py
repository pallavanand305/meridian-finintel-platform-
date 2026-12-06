"""Retrieval pipeline: query rewrite, hybrid search, graph expansion, rerank."""

from __future__ import annotations

from typing import Any

from libs.common.logging import get_logger
from libs.schemas.models import QueryFilters, RetrievedChunk

log = get_logger(__name__)

_SYNONYMS = {
    "mda": "management discussion and analysis",
    "md&a": "management discussion and analysis",
    "risk": "risk factors",
    "lawsuit": "litigation legal proceedings",
    "revenue": "net sales revenue",
    "profit": "net income operating margin",
    "debt": "borrowings indebtedness liquidity",
    "supply": "supply chain suppliers",
    "ceo": "chief executive officer",
}

_INTENT_TYPES = {
    "supplier": "Supplier",
    "suppliers": "Supplier",
    "competitor": "Competitor",
    "competitors": "Competitor",
    "compete": "Competitor",
    "executive": "Person",
    "executives": "Person",
    "ceo": "Person",
    "cfo": "Person",
    "region": "Region",
    "regions": "Region",
    "product": "Product",
    "products": "Product",
}

_RRF_K = 60

_SECTION_BOOSTS = {
    "risk": ("risk factors", 0.1),
    "revenue": ("md&a", 0.05),
    "sales": ("md&a", 0.05),
    "margin": ("md&a", 0.05),
    "litigation": ("legal proceedings", 0.05),
    "controls": ("controls and procedures", 0.04),
}


def rewrite_query(question: str) -> str:
    base = " ".join(question.strip().split())
    additions: list[str] = []
    lowered = base.lower()
    for term, expansion in _SYNONYMS.items():
        if term in lowered and expansion not in lowered:
            additions.append(expansion)
    return (base + (" " + " ".join(additions) if additions else "")).strip()


def rrf_fuse(result_lists: list[list[RetrievedChunk]]) -> list[RetrievedChunk]:
    """Reciprocal-rank fusion across the base and entity-anchored result lists."""
    scores: dict[str, float] = {}
    by_id: dict[str, RetrievedChunk] = {}
    for results in result_lists:
        for rank, rc in enumerate(results, start=1):
            cid = rc.chunk.chunk_id
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (_RRF_K + rank)
            by_id.setdefault(cid, rc)
    fused = [by_id[cid].model_copy(update={"score": round(scores[cid], 6)}) for cid in scores]
    fused.sort(key=lambda r: r.score, reverse=True)
    return fused


def rerank(question: str, results: list[RetrievedChunk]) -> list[RetrievedChunk]:
    lowered = question.lower()
    boosted: list[RetrievedChunk] = []
    for rc in results:
        section = rc.chunk.section.lower()
        bonus = 0.0
        for term, (section_hint, amount) in _SECTION_BOOSTS.items():
            if term in lowered and section_hint in section:
                bonus += amount
        if rc.chunk.company_name and rc.chunk.company_name.lower() in lowered:
            bonus += 0.03
        boosted.append(rc.model_copy(update={"score": round(rc.score + bonus, 6)}))
    boosted.sort(key=lambda r: r.score, reverse=True)
    return boosted


class RetrievalPipeline:
    def __init__(
        self,
        vector_store: Any,
        embedder: Any,
        *,
        graph_store: Any | None = None,
    ) -> None:
        self.vector_store = vector_store
        self.embedder = embedder
        self.graph_store = graph_store

    async def _graph_entities(self, tenant_id: str, filters: QueryFilters) -> list[dict[str, Any]]:
        if not self.graph_store or not filters.company_ciks:
            return []
        entities: list[dict[str, Any]] = []
        for cik in filters.company_ciks[:5]:
            try:
                neighbours = await self.graph_store.expand(tenant_id, cik, limit=10)
            except Exception as exc:  # noqa: BLE001 - graph is an optional boost
                log.warning("graph_expansion_failed", cik=cik, error=str(exc))
                continue
            entities.extend(n for n in neighbours if n.get("name"))
        return entities

    @staticmethod
    def _intent_types(question: str) -> set[str]:
        lowered = question.lower()
        return {kind for word, kind in _INTENT_TYPES.items() if word in lowered}

    async def retrieve(
        self,
        tenant_id: str,
        question: str,
        *,
        filters: QueryFilters | None = None,
        top_k: int = 8,
        use_graph: bool = True,
    ) -> tuple[list[RetrievedChunk], str]:
        if not tenant_id:
            raise ValueError("tenant_id is required for retrieval")
        filters = filters or QueryFilters()
        rewritten = rewrite_query(question)
        entities: list[dict[str, Any]] = []
        if use_graph:
            entities = await self._graph_entities(tenant_id, filters)
            if entities:
                rewritten = f"{rewritten} {' '.join(str(e['name']) for e in entities)}"
        vectors = await self.embedder.aembed([rewritten])
        query_vector = vectors[0] if vectors else []
        candidates = await self.vector_store.search(
            tenant_id,
            query_vector,
            query_text=rewritten,
            filters=filters,
            top_k=max(top_k * 2, top_k),
        )

        intent_types = self._intent_types(question) if use_graph else set()
        anchored: list[list[RetrievedChunk]] = []
        reserved: list[str] = []
        for entity in entities:
            if entity.get("type") not in intent_types:
                continue
            name = str(entity["name"])
            name_vector = (await self.embedder.aembed([name]))[0]
            hits = await self.vector_store.search(
                tenant_id,
                name_vector,
                query_text=name,
                filters=filters,
                top_k=max(top_k, 1),
            )
            if hits:
                anchored.append(hits)
                reserved.append(hits[0].chunk.chunk_id)
        if anchored:
            candidates = rrf_fuse([candidates, *anchored])

        ranked = rerank(question, candidates)
        if reserved:
            by_id = {rc.chunk.chunk_id: rc for rc in ranked}
            head = [by_id[cid] for cid in dict.fromkeys(reserved) if cid in by_id]
            head_ids = {rc.chunk.chunk_id for rc in head}
            ranked = head + [rc for rc in ranked if rc.chunk.chunk_id not in head_ids]
        return ranked[:top_k], rewritten
