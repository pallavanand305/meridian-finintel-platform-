"""Grounding evaluation: answers must be citation-verified and evidence-only."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "services" / "query-service") not in sys.path:
    sys.path.insert(0, str(_ROOT / "services" / "query-service"))

from queryservice.core.answer import AnswerService
from queryservice.core.llm import StubLLM
from queryservice.core.retrieval import RetrievalPipeline

from libs.common.config import Settings
from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import Chunk, FilingType, QueryFilters
from libs.storage.cache import InMemoryCache
from libs.storage.vector import InMemoryVectorStore

TENANT = "grounding-eval"
CIK = "1"

DOCS = [
    ("g-risk", "Apple Inc. faces supply chain risk and component shortages."),
    ("g-exec", "Apple CEO Tim Cook leads the company."),
    ("g-rev", "Apple reported revenue growth in the fiscal year."),
]

CASES = [
    ("What supply chain risks does Apple face?", "g-risk"),
    ("Who is Apple's CEO?", "g-exec"),
    ("How did Apple's revenue perform?", "g-rev"),
]


async def run_grounding_eval() -> dict:
    settings = Settings(environment="test", min_retrieval_score=0.0, embedding_dim=64)
    embedder = DeterministicEmbedder(settings.embedding_dim)
    store = InMemoryVectorStore()
    chunks = [
        Chunk(
            chunk_id=cid,
            tenant_id=TENANT,
            company_cik=CIK,
            company_name="Apple Inc.",
            accession="g-acc",
            filing_type=FilingType.TEN_K,
            filing_date=date(2024, 1, 1),
            section="Item 1A",
            text=text,
            char_start=0,
            char_end=len(text),
            text_hash=cid,
        )
        for cid, text in DOCS
    ]
    for chunk in chunks:
        chunk.embedding = embedder.embed([chunk.text])[0]
    await store.upsert(chunks)

    service = AnswerService(
        RetrievalPipeline(store, embedder),
        StubLLM(),
        InMemoryCache(),
        settings=settings,
    )
    corpus_ids = {c.chunk_id for c in chunks}
    total_citations = 0
    supported = 0
    answered = 0
    insufficient = 0
    for question, _gold in CASES:
        answer = await service.answer(
            TENANT, question, filters=QueryFilters(company_ciks=[CIK]), top_k=3
        )
        if answer.insufficient_evidence or not answer.citations:
            insufficient += 1
            continue
        answered += 1
        total_citations += len(answer.citations)
        supported += sum(1 for c in answer.citations if c.chunk_id in corpus_ids)
    precision = supported / total_citations if total_citations else 0.0
    return {
        "citation_precision": round(precision, 4),
        "answer_rate": round(answered / max(len(CASES), 1), 4),
        "insufficient_count": insufficient,
        "cases": len(CASES),
        "citations": total_citations,
    }
