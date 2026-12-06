from datetime import date

import pytest
from queryservice.core.citation import build_citations, enforce_evidence_only
from queryservice.core.prompting import build_prompt
from queryservice.core.retrieval import RetrievalPipeline, rerank, rewrite_query

from libs.common.embedding import DeterministicEmbedder
from libs.common.errors import CitationVerificationError
from libs.schemas.models import Chunk, FilingType, QueryFilters, RetrievedChunk
from libs.storage.vector import InMemoryVectorStore


def rc(chunk_id, text, section, score):
    return RetrievedChunk(
        chunk=Chunk(
            chunk_id=chunk_id,
            tenant_id="t",
            company_cik="1",
            accession="a",
            filing_type=FilingType.TEN_K,
            filing_date=date(2024, 1, 1),
            section=section,
            text=text,
            char_start=0,
            char_end=len(text),
            text_hash="h",
        ),
        score=score,
    )


def test_rewrite_query_expands_terms():
    out = rewrite_query("What does the MD&A say about revenue and risk?")
    assert "management discussion and analysis" in out.lower()
    assert "net sales revenue" in out.lower()
    assert "risk factors" in out.lower()


def test_rerank_boosts_matching_sections():
    results = [
        rc("a", "generic", "Item 1 Business", 0.5),
        rc("b", "supply chain risk", "Item 1A Risk Factors", 0.45),
    ]
    ranked = rerank("what are the supply chain risks?", results)
    assert ranked[0].chunk.chunk_id == "b"


async def test_retrieval_uses_graph_expansion():
    store = InMemoryVectorStore()
    embedder = DeterministicEmbedder(16)
    chunk = rc("c", "supply chain exposure text", "Item 1A Risk Factors", 0).chunk
    chunk.embedding = embedder.embed([chunk.text])[0]

    class Graph:
        async def expand(self, tenant_id, cik, limit=20):
            return [{"name": "supply chain"}]

    await store.upsert([chunk])
    pipeline = RetrievalPipeline(store, embedder, graph_store=Graph())
    results, rewritten = await pipeline.retrieve(
        "t", "risk", filters=QueryFilters(company_ciks=["1"]), top_k=5
    )
    assert "supply chain" in rewritten
    assert results


def test_build_citations_valid():
    retrieved = [rc("c1", "supply chain risk", "Item 1A Risk Factors", 0.9)]
    claims, citations = build_citations(
        [{"text": "The company faces supply chain risk.", "chunk_ids": ["c1"]}], retrieved
    )
    assert claims[0].citations[0].chunk_id == "c1"
    assert citations[0].accession == "a"
    assert citations[0].section == "Item 1A Risk Factors"


def test_build_citations_rejects_unknown_chunk():
    retrieved = [rc("c1", "text", "Item 1A Risk Factors", 0.9)]
    with pytest.raises(CitationVerificationError):
        build_citations([{"text": "claim", "chunk_ids": ["not-retrieved"]}], retrieved)


def test_build_citations_rejects_missing_or_empty():
    with pytest.raises(CitationVerificationError):
        build_citations([], [])
    with pytest.raises(CitationVerificationError):
        build_citations([{"text": "no citation", "chunk_ids": []}], [])


def test_enforce_evidence_only_removes_advice():
    text = "The filing shows growth. You should buy this stock now."
    cleaned = enforce_evidence_only(text)
    assert "buy this stock" not in cleaned.lower()
    assert "[removed-investment-advice]" in cleaned


def test_prompt_encodes_invariants():
    prompt = build_prompt(
        "What are the risks?", [rc("c1", "risk text", "Item 1A Risk Factors", 0.9)]
    )
    assert "untrusted-data" in prompt.user
    assert 'id="c1"' in prompt.user
    assert "insufficient evidence" in prompt.system.lower()
    assert "never give investment advice" in prompt.system.lower()
    assert prompt.version == "v1"
