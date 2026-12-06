from datetime import date

from ingestion.pipelines.ingest import IngestionPipeline

from libs.common.embedding import DeterministicEmbedder
from libs.schemas.models import Company, FilingSummary, FilingType
from libs.storage.objectstore import InMemoryObjectStore
from libs.storage.vector import InMemoryVectorStore

HTML = b"""
<html><body>
<h1>Item 1A. Risk Factors</h1>
<p>The Company faces supply chain risk and competition. Macroeconomic conditions may
reduce demand for products and services and adversely affect results.</p>
<h1>Item 7. Management's Discussion and Analysis</h1>
<p>Revenue grew due to services. Operating margin expanded on cost discipline.</p>
</body></html>
"""


class FakeFetcher:
    def __init__(self):
        self.company = Company(cik="0000320193", ticker="AAPL", name="Apple Inc.")
        self.filing = FilingSummary(
            accession="0000320193-24-000123",
            cik="0000320193",
            company_name="Apple Inc.",
            filing_type=FilingType.TEN_K,
            filing_date=date(2024, 11, 1),
            primary_document="aapl-20240928.htm",
            source_url="https://www.sec.gov/Archives/edgar/data/320193/x.htm",
        )
        self.downloads = 0

    async def resolve_ticker(self, ticker):
        return self.company

    async def get_company(self, cik):
        return self.company

    async def list_filings(self, cik, filing_types=None, limit=5):
        return [self.filing]

    async def fetch_and_cache(self, filing):
        self.downloads += 1
        return HTML, f"raw/{filing.cik}/{filing.accession}/doc.htm"

    async def close(self):
        return None


class FakePublisher:
    def __init__(self):
        self.events = []

    async def publish(self, event):
        self.events.append(event)


async def test_pipeline_end_to_end_and_idempotency():
    store = InMemoryVectorStore()
    objects = InMemoryObjectStore()
    publisher = FakePublisher()
    fetcher = FakeFetcher()
    pipeline = IngestionPipeline(
        fetcher,
        DeterministicEmbedder(64),
        store,
        objects,
        publisher,
        tenant_id="tenant-a",
    )

    result = await pipeline.ingest_ticker("AAPL")
    assert result.filings_processed == 1
    assert result.chunks_indexed > 0
    count_first = await store.count("tenant-a")
    assert count_first == result.chunks_indexed
    types = {e["event_type"] for e in publisher.events}
    assert "FilingIngested" in types
    assert "ChunkEmbedded" in types

    result2 = await pipeline.ingest_ticker("AAPL")
    assert result2.duplicates_skipped == 1
    assert result2.chunks_indexed == 0
    assert await store.count("tenant-a") == count_first
    assert fetcher.downloads == 1


async def test_pipeline_tenant_isolation():
    store = InMemoryVectorStore()
    pipeline = IngestionPipeline(
        FakeFetcher(),
        DeterministicEmbedder(64),
        store,
        InMemoryObjectStore(),
        None,
        tenant_id="tenant-a",
    )
    await pipeline.ingest_ticker("AAPL")
    assert await store.count("tenant-a") > 0
    assert await store.count("tenant-b") == 0
