from datetime import date

import pytest
from graphbuilder.builder import GraphBuilder

from libs.schemas.models import Chunk, FilingType
from libs.storage.graph import InMemoryGraphStore
from libs.storage.vector import InMemoryVectorStore


def make_chunk(chunk_id: str, tenant: str = "t", cik: str = "1", name: str = "Apple Inc.") -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        tenant_id=tenant,
        company_cik=cik,
        company_name=name,
        accession="acc-1",
        filing_type=FilingType.TEN_K,
        filing_date=date(2024, 1, 1),
        section="Item 1A",
        text="Apple CEO Tim Cook leads the company. Acme Corporation supplies components to Apple Inc.",
        text_hash="h",
    )


@pytest.fixture
def stores():
    return InMemoryVectorStore(), InMemoryGraphStore()


async def test_builder_writes_graph_with_provenance(stores):
    vector, graph = stores
    await vector.upsert([make_chunk("c1")])
    builder = GraphBuilder(vector, graph)
    result = await builder.process_chunk("t", "c1")
    assert result is not None
    view = await graph.get_company_graph("t", "1")
    assert view["company"]["type"] == "Company"
    assert view["edges"]
    assert view["company"]["provenance"][0]["chunk_id"] == "c1"


async def test_builder_is_idempotent(stores):
    vector, graph = stores
    await vector.upsert([make_chunk("c1")])
    builder = GraphBuilder(vector, graph)
    await builder.process_chunk("t", "c1")
    first = await graph.get_company_graph("t", "1")
    await builder.process_chunk("t", "c1")
    await builder.handle_event({"event_type": "ChunkEmbedded", "tenant_id": "t", "chunk_id": "c1"})
    second = await graph.get_company_graph("t", "1")
    assert len(second["nodes"]) == len(first["nodes"])
    assert len(second["edges"]) == len(first["edges"])
    assert len(second["company"]["provenance"]) == 1


async def test_builder_tenant_isolation(stores):
    vector, graph = stores
    await vector.upsert([make_chunk("c1", tenant="t")])
    builder = GraphBuilder(vector, graph)
    assert await builder.process_chunk("other", "c1") is None
    view = await graph.get_company_graph("other", "1")
    assert view["company"] is None


async def test_rebuild(stores):
    vector, graph = stores
    await vector.upsert([make_chunk("c1"), make_chunk("c2")])
    builder = GraphBuilder(vector, graph)
    summary = await builder.rebuild("t")
    assert summary == {"chunks": 2, "processed": 2}
