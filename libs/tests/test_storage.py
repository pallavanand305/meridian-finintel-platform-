from datetime import date

import pytest

from libs.schemas.models import Chunk, FilingType, QueryFilters
from libs.storage.cache import InMemoryCache
from libs.storage.graph import InMemoryGraphStore
from libs.storage.objectstore import InMemoryObjectStore
from libs.storage.queue import InMemoryQueue
from libs.storage.vector import InMemoryVectorStore, cosine, keyword_score


def make_chunk(chunk_id="c1", tenant="t1", text="The company faces supply chain risk.", **kw):
    base = {
        "chunk_id": chunk_id,
        "tenant_id": tenant,
        "company_cik": "0000320193",
        "company_name": "Apple Inc.",
        "accession": "0000320193-24-000123",
        "filing_type": FilingType.TEN_K,
        "filing_date": date(2024, 1, 1),
        "section": "Item 1A Risk Factors",
        "text": text,
        "text_hash": "hash-" + chunk_id,
        "embedding": [1.0, 0.0, 0.0],
    }
    base.update(kw)
    return Chunk(**base)


def test_cosine_and_keyword():
    assert cosine([1, 0], [1, 0]) == 1.0
    assert cosine([1, 0], [0, 1]) == 0.0
    assert cosine([], [1]) == 0.0
    assert keyword_score("supply chain", "supply chain risk") == 1.0


async def test_vector_upsert_idempotent_and_tenant_isolation():
    store = InMemoryVectorStore()
    chunk = make_chunk()
    assert await store.upsert([chunk]) == 1
    assert await store.upsert([chunk]) == 0  # same id -> no duplicate
    assert await store.count("t1") == 1

    # tenant B cannot see tenant A's chunk
    assert await store.get_chunk("t2", "c1") is None
    results = await store.search("t2", [1.0, 0.0, 0.0], query_text="supply chain")
    assert results == []
    results = await store.search("t1", [1.0, 0.0, 0.0], query_text="supply chain")
    assert len(results) == 1
    assert results[0].chunk.chunk_id == "c1"


async def test_vector_filters_and_delete():
    store = InMemoryVectorStore()
    await store.upsert(
        [
            make_chunk("c1", text="supply chain risk"),
            make_chunk("c2", text="revenue growth", filing_type=FilingType.TEN_Q, accession="acc2"),
        ]
    )
    only_10k = await store.search(
        "t1", [1, 0, 0], filters=QueryFilters(filing_types=[FilingType.TEN_K]), top_k=10
    )
    assert [r.chunk.chunk_id for r in only_10k] == ["c1"]
    removed = await store.delete_filing("t1", "0000320193-24-000123")
    assert removed == 1
    assert await store.count("t1") == 1
    assert await store.get_filing("t1", "acc2") is not None


async def test_object_store_roundtrip():
    store = InMemoryObjectStore()
    await store.put_bytes("raw/x.txt", b"hello")
    assert await store.exists("raw/x.txt")
    assert await store.get_bytes("raw/x.txt") == b"hello"
    await store.put_json("raw/j.json", {"a": 1})
    assert await store.get_json("raw/j.json") == {"a": 1}
    with pytest.raises(KeyError):
        await store.get_bytes("missing")


async def test_cache_ttl_and_incr():
    cache = InMemoryCache()
    await cache.set("k", "v", ttl_seconds=60)
    assert await cache.get("k") == "v"
    assert await cache.incr("counter") == 1
    assert await cache.incr("counter") == 2
    await cache.delete("k")
    assert await cache.get("k") is None


async def test_queue_retry_and_dlq():
    queue = InMemoryQueue(max_retries=2)
    await queue.publish({"event_type": "Test", "n": 1})
    calls = {"n": 0}

    async def failing(event):
        calls["n"] += 1
        raise RuntimeError("boom")

    assert await queue.consume_once(failing) is True
    assert await queue.consume_once(failing) is True
    assert len(queue.dlq) == 1
    assert calls["n"] == 2


async def test_graph_store_provenance_and_isolation():
    graph = InMemoryGraphStore()
    await graph.upsert_entities(
        "t1",
        [
            {"key": "Company:1", "type": "Company", "name": "Acme", "provenance": ["c1"]},
            {"key": "Person:1", "type": "Person", "name": "Jane", "provenance": ["c1"]},
        ],
    )
    await graph.upsert_relations(
        "t1",
        [
            {
                "source": "Person:1",
                "type": "executive_of",
                "target": "Company:1",
                "provenance": ["c1"],
            }
        ],
    )
    view = await graph.get_company_graph("t1", "1")
    assert view["company"]["name"] == "Acme"
    assert len(view["edges"]) == 1
    assert (await graph.get_company_graph("t2", "1"))["company"] is None
    related = await graph.expand("t1", "1")
    assert any(n["name"] == "Jane" for n in related)
