"""Compare vector-only vs graph-expanded retrieval on multi-hop questions.

This is the reproducible artefact behind docs/architecture/retrieval-evaluation.md.
Run: ``python -m ml.evaluation.retrieval_eval``.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
for _path in (_ROOT / "services" / "query-service", _ROOT / "services" / "graph-builder"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from graphbuilder.extractors import RuleBasedExtractor
from queryservice.core.retrieval import RetrievalPipeline

from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import Chunk, FilingType, QueryFilters
from libs.storage.graph import InMemoryGraphStore
from libs.storage.vector import InMemoryVectorStore

TENANT = "eval-tenant"
EMBED_DIM = 128


@dataclass
class Case:
    question: str
    cik: str
    gold_chunk_ids: list[str]


@dataclass
class Doc:
    chunk_id: str
    cik: str
    company_name: str
    text: str


CORPUS = [
    Doc(
        "aapl-risk",
        "1",
        "Apple Inc.",
        "Apple Inc. faces intense competition and supply chain risk.",
    ),
    Doc("acme-supplier", "1", "Apple Inc.", "Acme Corporation supplies components to Apple Inc."),
    Doc("aapl-exec", "1", "Apple Inc.", "Apple CEO Tim Cook leads the company."),
    Doc("tsla-risk", "2", "Tesla Inc.", "Tesla Inc. faces battery supply and production risk."),
    Doc("panasonic-supplier", "2", "Tesla Inc.", "Panasonic supplies battery cells to Tesla Inc."),
    Doc("unrelated", "3", "Microsoft Corp.", "Microsoft reports cloud revenue growth."),
]

CASES = [
    Case("Which suppliers are exposed to Apple's supply chain risk?", "1", ["acme-supplier"]),
    Case(
        "Which suppliers are exposed to Tesla's battery supply risk?", "2", ["panasonic-supplier"]
    ),
]


def _chunks() -> list[Chunk]:
    return [
        Chunk(
            chunk_id=doc.chunk_id,
            tenant_id=TENANT,
            company_cik=doc.cik,
            company_name=doc.company_name,
            accession=f"acc-{doc.cik}",
            filing_type=FilingType.TEN_K,
            filing_date=date(2024, 1, 1),
            section="Item 1A",
            text=doc.text,
            text_hash=doc.chunk_id,
        )
        for doc in CORPUS
    ]


def recall_at_k(retrieved: list[str], gold: list[str], k: int) -> float:
    top = retrieved[:k]
    return 1.0 if any(g in top for g in gold) else 0.0


def reciprocal_rank(retrieved: list[str], gold: list[str]) -> float:
    for rank, cid in enumerate(retrieved, start=1):
        if cid in gold:
            return 1.0 / rank
    return 0.0


async def run(k: int = 1) -> dict[str, Any]:
    embedder = DeterministicEmbedder(EMBED_DIM)
    store = InMemoryVectorStore()
    graph = InMemoryGraphStore()
    chunks = _chunks()
    embeddings = await embedder.aembed([c.text for c in chunks])
    for chunk, vector in zip(chunks, embeddings, strict=False):
        chunk.embedding = vector
    await store.upsert(chunks)

    extractor = RuleBasedExtractor()
    for chunk in chunks:
        result = extractor.extract(
            chunk.text,
            tenant_id=TENANT,
            company_cik=chunk.company_cik,
            company_name=chunk.company_name or chunk.company_cik,
            chunk_id=chunk.chunk_id,
            accession=chunk.accession,
        )
        await graph.upsert_entities(TENANT, [e.model_dump(mode="json") for e in result.entities])
        await graph.upsert_relations(TENANT, [r.model_dump(mode="json") for r in result.relations])

    pipeline = RetrievalPipeline(store, embedder, graph_store=graph)

    async def retrieve(question: str, cik: str, *, expand: bool) -> list[str]:
        results, _rewritten = await pipeline.retrieve(
            TENANT,
            question,
            filters=QueryFilters(company_ciks=[cik]),
            top_k=k,
            use_graph=expand,
        )
        return [r.chunk.chunk_id for r in results]

    async def evaluate(fn: Callable[[str, str], Awaitable[list[str]]]) -> dict[str, Any]:
        per_case = []
        for case in CASES:
            retrieved = await fn(case.question, case.cik)
            per_case.append(
                {
                    "question": case.question,
                    "gold": case.gold_chunk_ids,
                    "retrieved": retrieved,
                    "recall": recall_at_k(retrieved, case.gold_chunk_ids, k),
                    "rr": reciprocal_rank(retrieved, case.gold_chunk_ids),
                }
            )
        n = max(len(per_case), 1)
        return {
            f"recall@{k}": round(sum(c["recall"] for c in per_case) / n, 4),
            "mrr": round(sum(c["rr"] for c in per_case) / n, 4),
            "cases": per_case,
        }

    vector_only = await evaluate(lambda q, c: retrieve(q, c, expand=False))
    graph_expanded = await evaluate(lambda q, c: retrieve(q, c, expand=True))
    return {
        "k": k,
        "dataset": "synthetic multi-hop supplier questions",
        "num_cases": len(CASES),
        "vector_only": vector_only,
        "graph_expanded": graph_expanded,
        "delta": {
            f"recall@{k}": round(graph_expanded[f"recall@{k}"] - vector_only[f"recall@{k}"], 4),
            "mrr": round(graph_expanded["mrr"] - vector_only["mrr"], 4),
        },
    }


if __name__ == "__main__":
    import asyncio

    print(json.dumps(asyncio.run(run()), indent=2))
