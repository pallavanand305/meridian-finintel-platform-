from datetime import date

from queryservice.core.answer import AnswerService
from queryservice.core.llm import StubLLM, _parse_llm_json, get_llm
from queryservice.core.retrieval import RetrievalPipeline

from libs.common.config import Settings
from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import Chunk, FilingType, RetrievedChunk
from libs.storage.cache import InMemoryCache
from libs.storage.vector import InMemoryVectorStore


def rc(score=0.9):
    text = "The Company faces supply chain risk and macroeconomic conditions. Demand may decline."
    return RetrievedChunk(
        chunk=Chunk(
            chunk_id="c1",
            tenant_id="t",
            company_cik="1",
            accession="a",
            filing_type=FilingType.TEN_K,
            filing_date=date(2024, 1, 1),
            section="Item 1A Risk Factors",
            text=text,
            char_start=0,
            char_end=len(text),
            text_hash="h",
        ),
        score=score,
    )


async def test_stub_llm_produces_cited_claims():
    result = await StubLLM().generate("risks?", [rc()])
    assert result.claims
    assert result.claims[0]["chunk_ids"] == ["c1"]
    assert result.answer


async def test_stub_llm_ignores_zero_score():
    result = await StubLLM().generate("risks?", [rc(score=0.0)])
    assert result.claims == []


def test_get_llm_factory_stub():
    assert isinstance(get_llm(Settings(llm_provider="stub")), StubLLM)


def test_parse_llm_json_handles_fences():
    result = _parse_llm_json('```json\n{"answer":"x","claims":[]}\n```', "m")
    assert result.answer == "x"


async def test_answer_service_insufficient_without_evidence():
    store = InMemoryVectorStore()
    embedder = DeterministicEmbedder(32)
    service = AnswerService(
        RetrievalPipeline(store, embedder),
        StubLLM(),
        InMemoryCache(),
        settings=Settings(embedding_dim=32),
    )
    answer = await service.answer("t1", "anything?")
    assert answer.insufficient_evidence is True
    assert answer.citations == []
    assert "not investment advice" in answer.disclaimer.lower()


async def test_answer_service_returns_verified_citations_and_caches():
    store = InMemoryVectorStore()
    embedder = DeterministicEmbedder(32)
    chunk = rc().chunk
    chunk.embedding = embedder.embed([chunk.text])[0]
    await store.upsert([chunk])
    cache = InMemoryCache()
    service = AnswerService(
        RetrievalPipeline(store, embedder),
        StubLLM(),
        cache,
        settings=Settings(embedding_dim=32),
    )
    answer = await service.answer("t", "supply chain risk")
    assert answer.insufficient_evidence is False
    assert answer.citations and answer.citations[0].chunk_id == "c1"
    assert all(c.section == "Item 1A Risk Factors" for c in answer.citations)
    cached = await service.answer("t", "supply chain risk")
    assert cached.latency_ms == 0
