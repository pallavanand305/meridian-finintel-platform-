from datetime import date

from graphbuilder.builder import GraphBuilder
from ingestion.chunkers.semantic import chunk_document
from ingestion.parsers.document import ParsedDocument, detect_sections, normalize_text
from queryservice.core.answer import AnswerService
from queryservice.core.llm import StubLLM
from queryservice.core.retrieval import RetrievalPipeline

from libs.common.config import Settings
from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import FilingType, QueryFilters
from libs.storage.cache import InMemoryCache
from libs.storage.graph import InMemoryGraphStore
from libs.storage.vector import InMemoryVectorStore

TENANT = "integration-tenant"
CIK = "320193"
ACCESSION = "0000320193-24-000001"

DOCUMENT = normalize_text(
    """
    Item 1A. Risk Factors
    Apple Inc. faces significant supply chain risk and component shortages in China.
    The company also faces intense competition and litigation risk.

    Item 7. Management's Discussion and Analysis
    Apple reported revenue growth and stable operating margins in the fiscal year.
    """
)


def build_chunks():
    sections = detect_sections(DOCUMENT)
    doc = ParsedDocument(text=DOCUMENT, sections=sections)
    embedder = DeterministicEmbedder(64)
    chunks = chunk_document(
        doc,
        tenant_id=TENANT,
        company_cik=CIK,
        company_name="Apple Inc.",
        accession=ACCESSION,
        filing_type=FilingType.TEN_K,
        filing_date=date(2024, 1, 1),
        max_chars=400,
        overlap=50,
    )
    for chunk in chunks:
        chunk.embedding = embedder.embed([chunk.text])[0]
    return chunks, embedder


async def test_ingest_to_answer_flow_with_citations():
    chunks, embedder = build_chunks()
    assert chunks
    store = InMemoryVectorStore()
    graph = InMemoryGraphStore()
    await store.upsert(chunks)
    await GraphBuilder(store, graph).rebuild(TENANT)

    settings = Settings(environment="test", min_retrieval_score=0.0, embedding_dim=64)
    service = AnswerService(
        RetrievalPipeline(store, embedder, graph_store=graph),
        StubLLM(),
        InMemoryCache(),
        settings=settings,
    )
    answer = await service.answer(
        TENANT,
        "What supply chain risks does Apple face?",
        filters=QueryFilters(company_ciks=[CIK]),
        top_k=5,
    )
    assert answer.insufficient_evidence is False
    assert answer.citations
    assert answer.disclaimer
    chunk_ids = {chunk.chunk_id for chunk in chunks}
    assert all(citation.chunk_id in chunk_ids for citation in answer.citations)
    assert all(citation.accession == ACCESSION for citation in answer.citations)

    view = await graph.get_company_graph(TENANT, CIK)
    assert view["company"]["type"] == "Company"
    assert any(edge["type"] == "exposed_to" for edge in view["edges"])


async def test_tenant_isolation_end_to_end():
    chunks, embedder = build_chunks()
    store = InMemoryVectorStore()
    await store.upsert(chunks)
    settings = Settings(environment="test", min_retrieval_score=0.0, embedding_dim=64)
    service = AnswerService(
        RetrievalPipeline(store, embedder),
        StubLLM(),
        InMemoryCache(),
        settings=settings,
    )
    answer = await service.answer(
        "other-tenant",
        "What supply chain risks does Apple face?",
        filters=QueryFilters(company_ciks=[CIK]),
    )
    assert answer.insufficient_evidence is True
    assert answer.citations == []
