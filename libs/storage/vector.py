"""Vector stores: an in-memory hybrid store for tests/local and a Qdrant adapter.

Decision (ADR-002): a single Qdrant collection with a mandatory ``tenant_id``
payload filter and payload index per tenant, rather than a collection per
tenant. This keeps collection count manageable while tenant isolation is
enforced in code and verified by tests.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any

from libs.common.logging import get_logger
from libs.schemas.models import Chunk, FilingSummary, QueryFilters, RetrievedChunk

log = get_logger(__name__)
_TOKEN = re.compile(r"[a-z0-9]+")

_DENSE_WEIGHT = 0.7
_KEYWORD_WEIGHT = 0.3


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def keyword_score(query: str, text: str) -> float:
    q = _tokens(query)
    if not q:
        return 0.0
    t = _tokens(text)
    if not t:
        return 0.0
    return len(q & t) / len(q)


def _matches(chunk: Chunk, filters: QueryFilters | None) -> bool:
    if filters is None:
        return True
    if filters.company_ciks and chunk.company_cik not in filters.company_ciks:
        return False
    if filters.filing_types and chunk.filing_type not in filters.filing_types:
        return False
    if filters.date_from and chunk.filing_date < filters.date_from:
        return False
    if filters.date_to and chunk.filing_date > filters.date_to:
        return False
    if filters.sections and chunk.section not in filters.sections:
        return False
    return True


class InMemoryVectorStore:
    """Hybrid dense + keyword store with mandatory tenant isolation."""

    def __init__(self) -> None:
        self._chunks: dict[str, Chunk] = {}
        self._embeddings: dict[str, list[float]] = {}
        self._by_tenant: dict[str, set[str]] = defaultdict(set)
        self._by_accession: dict[str, set[str]] = defaultdict(set)

    async def upsert(self, chunks: list[Chunk]) -> int:
        inserted = 0
        for chunk in chunks:
            if not chunk.tenant_id:
                raise ValueError("chunk.tenant_id is required")
            existing = self._chunks.get(chunk.chunk_id)
            if existing is None:
                inserted += 1
            self._chunks[chunk.chunk_id] = chunk
            if chunk.embedding is not None:
                self._embeddings[chunk.chunk_id] = chunk.embedding
            self._by_tenant[chunk.tenant_id].add(chunk.chunk_id)
            self._by_accession[f"{chunk.tenant_id}:{chunk.accession}"].add(chunk.chunk_id)
        return inserted

    async def search(
        self,
        tenant_id: str,
        query_vector: list[float],
        *,
        query_text: str = "",
        filters: QueryFilters | None = None,
        top_k: int = 8,
    ) -> list[RetrievedChunk]:
        if not tenant_id:
            raise ValueError("tenant_id is required for search")
        results: list[RetrievedChunk] = []
        for chunk_id in self._by_tenant.get(tenant_id, set()):
            chunk = self._chunks[chunk_id]
            if chunk.tenant_id != tenant_id:
                continue
            if not _matches(chunk, filters):
                continue
            dense = cosine(query_vector, self._embeddings.get(chunk_id, []))
            kw = keyword_score(query_text, chunk.text)
            score = _DENSE_WEIGHT * dense + _KEYWORD_WEIGHT * kw
            results.append(
                RetrievedChunk(
                    chunk=chunk,
                    score=round(score, 6),
                    retrieval_source="hybrid" if kw and dense else ("keyword" if kw else "dense"),
                )
            )
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    async def get_chunk(self, tenant_id: str, chunk_id: str) -> Chunk | None:
        chunk = self._chunks.get(chunk_id)
        if chunk is None or chunk.tenant_id != tenant_id:
            return None
        return chunk

    async def delete_filing(self, tenant_id: str, accession: str) -> int:
        ids = self._by_accession.pop(f"{tenant_id}:{accession}", set())
        for chunk_id in ids:
            self._chunks.pop(chunk_id, None)
            self._embeddings.pop(chunk_id, None)
            self._by_tenant[tenant_id].discard(chunk_id)
        return len(ids)

    async def list_companies(self, tenant_id: str) -> list[dict[str, Any]]:
        companies: dict[str, dict[str, Any]] = {}
        for chunk_id in self._by_tenant.get(tenant_id, set()):
            chunk = self._chunks[chunk_id]
            companies.setdefault(
                chunk.company_cik,
                {
                    "cik": chunk.company_cik,
                    "name": chunk.company_name or chunk.company_cik,
                    "filings": set(),
                },
            )
            companies[chunk.company_cik]["filings"].add(chunk.accession)
        out = []
        for item in companies.values():
            item["filing_count"] = len(item["filings"])
            item["filings"] = sorted(item["filings"])
            out.append(item)
        return sorted(out, key=lambda c: c["name"])

    async def get_filing(self, tenant_id: str, accession: str) -> FilingSummary | None:
        ids = self._by_accession.get(f"{tenant_id}:{accession}")
        if not ids:
            return None
        chunk = self._chunks[next(iter(ids))]
        return FilingSummary(
            accession=chunk.accession,
            cik=chunk.company_cik,
            company_name=chunk.company_name,
            filing_type=chunk.filing_type,
            filing_date=chunk.filing_date,
            source_url=chunk.source_url,
            primary_document=chunk.source_url.split("/")[-1] if chunk.source_url else None,
        )

    async def count(self, tenant_id: str) -> int:
        return sum(
            1
            for cid in self._by_tenant.get(tenant_id, set())
            if self._chunks[cid].tenant_id == tenant_id
        )

    async def iter_chunks(self, tenant_id: str) -> list[Chunk]:
        return [
            self._chunks[cid]
            for cid in self._by_tenant.get(tenant_id, set())
            if self._chunks[cid].tenant_id == tenant_id
        ]


class QdrantVectorStore:
    """Async Qdrant adapter. Single collection, mandatory tenant payload filter."""

    def __init__(
        self,
        url: str,
        *,
        api_key: str | None = None,
        prefix: str = "finintel",
        dim: int = 384,
    ) -> None:
        self.url = url
        self.api_key = api_key
        self.collection = f"{prefix}_chunks"
        self.dim = dim
        self._client: Any = None

    def _client_or_create(self) -> Any:
        if self._client is None:
            from qdrant_client import AsyncQdrantClient

            self._client = AsyncQdrantClient(url=self.url, api_key=self.api_key or None)
        return self._client

    async def ensure_collection(self) -> None:
        from qdrant_client.http import models as qm

        client = self._client_or_create()
        existing = await client.get_collections()
        names = {c.name for c in existing.collections}
        if self.collection not in names:
            await client.create_collection(
                collection_name=self.collection,
                vectors_config=qm.VectorParams(size=self.dim, distance=qm.Distance.COSINE),
            )
        for field in ("tenant_id", "company_cik", "accession", "filing_type", "section"):
            try:
                await client.create_payload_index(
                    collection_name=self.collection,
                    field_name=field,
                    field_schema=qm.PayloadSchemaType.KEYWORD,
                )
            except Exception:  # index may already exist
                pass

    def _to_payload(self, chunk: Chunk) -> dict[str, Any]:
        payload = chunk.model_dump(mode="json", exclude={"embedding"})
        return payload

    async def upsert(self, chunks: list[Chunk]) -> int:
        from qdrant_client.http import models as qm

        if not chunks:
            return 0
        client = self._client_or_create()
        await self.ensure_collection()
        points = [
            qm.PointStruct(
                id=chunk.chunk_id,
                vector=chunk.embedding or [0.0] * self.dim,
                payload=self._to_payload(chunk),
            )
            for chunk in chunks
        ]
        await client.upsert(collection_name=self.collection, points=points, wait=True)
        return len(points)

    async def search(
        self,
        tenant_id: str,
        query_vector: list[float],
        *,
        query_text: str = "",
        filters: QueryFilters | None = None,
        top_k: int = 8,
    ) -> list[RetrievedChunk]:
        from qdrant_client.http import models as qm

        if not tenant_id:
            raise ValueError("tenant_id is required for search")
        client = self._client_or_create()
        must: list[Any] = [qm.FieldCondition(key="tenant_id", match=qm.MatchValue(value=tenant_id))]
        if filters:
            if filters.company_ciks:
                must.append(
                    qm.FieldCondition(
                        key="company_cik", match=qm.MatchAny(any=filters.company_ciks)
                    )
                )
            if filters.filing_types:
                must.append(
                    qm.FieldCondition(
                        key="filing_type",
                        match=qm.MatchAny(any=[f.value for f in filters.filing_types]),
                    )
                )
            if filters.sections:
                must.append(
                    qm.FieldCondition(key="section", match=qm.MatchAny(any=filters.sections))
                )
        query_filter = qm.Filter(must=must)
        hits = await client.search(
            collection_name=self.collection,
            query_vector=query_vector,
            query_filter=query_filter,
            limit=top_k,
            with_payload=True,
        )
        out: list[RetrievedChunk] = []
        for hit in hits:
            payload = dict(hit.payload or {})
            payload.pop("score", None)
            chunk = Chunk.model_validate(payload)
            out.append(
                RetrievedChunk(chunk=chunk, score=float(hit.score), retrieval_source="qdrant")
            )
        return out

    async def get_chunk(self, tenant_id: str, chunk_id: str) -> Chunk | None:
        client = self._client_or_create()
        records = await client.retrieve(
            collection_name=self.collection, ids=[chunk_id], with_payload=True
        )
        if not records:
            return None
        payload = dict(records[0].payload or {})
        chunk = Chunk.model_validate(payload)
        return chunk if chunk.tenant_id == tenant_id else None

    async def delete_filing(self, tenant_id: str, accession: str) -> int:
        from qdrant_client.http import models as qm

        client = self._client_or_create()
        flt = qm.Filter(
            must=[
                qm.FieldCondition(key="tenant_id", match=qm.MatchValue(value=tenant_id)),
                qm.FieldCondition(key="accession", match=qm.MatchValue(value=accession)),
            ]
        )
        await client.delete(
            collection_name=self.collection,
            points_selector=qm.FilterSelector(filter=flt),
            wait=True,
        )
        return 1

    async def list_companies(self, tenant_id: str) -> list[dict[str, Any]]:
        return []

    async def get_filing(self, tenant_id: str, accession: str) -> FilingSummary | None:
        return None

    async def count(self, tenant_id: str) -> int:
        from qdrant_client.http import models as qm

        client = self._client_or_create()
        result = await client.count(
            collection_name=self.collection,
            count_filter=qm.Filter(
                must=[qm.FieldCondition(key="tenant_id", match=qm.MatchValue(value=tenant_id))]
            ),
        )
        return int(result.count)

    async def iter_chunks(self, tenant_id: str, *, limit: int = 10000) -> list[Chunk]:
        from qdrant_client.http import models as qm

        client = self._client_or_create()
        records, _offset = await client.scroll(
            collection_name=self.collection,
            scroll_filter=qm.Filter(
                must=[qm.FieldCondition(key="tenant_id", match=qm.MatchValue(value=tenant_id))]
            ),
            limit=limit,
            with_payload=True,
        )
        return [Chunk.model_validate(dict(r.payload or {})) for r in records]


VectorStore = InMemoryVectorStore
