import asyncio
from datetime import date

import pytest
from queryservice.container import QueryContainer
from queryservice.core.answer import AnswerService
from queryservice.core.feedback import InMemoryFeedbackRepository
from queryservice.core.llm import StubLLM
from queryservice.core.retrieval import RetrievalPipeline

from libs.common.config import Settings
from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import Chunk, FilingType
from libs.storage.cache import InMemoryCache
from libs.storage.graph import InMemoryGraphStore
from libs.storage.vector import InMemoryVectorStore


def make_chunk(chunk_id, tenant, text, section, accession="acc-1", cik="0000320193", **kw):
    return Chunk(
        chunk_id=chunk_id,
        tenant_id=tenant,
        company_cik=cik,
        company_name="Apple Inc.",
        accession=accession,
        filing_type=FilingType.TEN_K,
        filing_date=date(2024, 11, 1),
        section=section,
        text=text,
        char_start=0,
        char_end=len(text),
        text_hash="h-" + chunk_id,
        **kw,
    )


RISK_TEXT = (
    "The Company's business is subject to supply chain risk and macroeconomic conditions. "
    "Global demand for products may decline and harm operating results."
)
MDA_TEXT = (
    "Net sales increased in the fiscal year due to services growth. "
    "Gross margin expanded on cost discipline."
)


@pytest.fixture
def seeded_container():
    settings = Settings(environment="test", embedding_dim=64)
    embedder = DeterministicEmbedder(64)
    store = InMemoryVectorStore()
    risk = make_chunk("chunk-risk", "tenant-a", RISK_TEXT, "Item 1A Risk Factors")
    mda = make_chunk("chunk-mda", "tenant-a", MDA_TEXT, "Item 7 MD&A", accession="acc-2")
    for chunk in (risk, mda):
        chunk.embedding = embedder.embed([chunk.text])[0]
    asyncio.run(store.upsert([risk, mda]))

    graph = InMemoryGraphStore()
    asyncio.run(
        graph.upsert_entities(
            "tenant-a",
            [
                {
                    "key": "Company:0000320193",
                    "type": "Company",
                    "name": "Apple Inc.",
                    "provenance": ["chunk-risk"],
                },
                {
                    "key": "RiskFactor:supply",
                    "type": "RiskFactor",
                    "name": "supply chain",
                    "provenance": ["chunk-risk"],
                },
            ],
        )
    )
    asyncio.run(
        graph.upsert_relations(
            "tenant-a",
            [
                {
                    "source": "Company:0000320193",
                    "type": "exposed_to",
                    "target": "RiskFactor:supply",
                    "provenance": ["chunk-risk"],
                }
            ],
        )
    )

    cache = InMemoryCache()
    llm = StubLLM()
    retrieval = RetrievalPipeline(store, embedder, graph_store=graph)
    answer_service = AnswerService(retrieval, llm, cache, settings=settings)
    return QueryContainer(
        settings=settings,
        embedder=embedder,
        vector_store=store,
        graph_store=graph,
        cache=cache,
        llm=llm,
        retrieval=retrieval,
        answer_service=answer_service,
        feedback=InMemoryFeedbackRepository(),
    )
