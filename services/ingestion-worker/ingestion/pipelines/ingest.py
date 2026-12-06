"""End-to-end ingestion pipeline: fetch -> parse -> chunk -> embed -> upsert -> emit.

Idempotency: chunk IDs are deterministic from (tenant, accession, section,
index, text hash). A filing already present for the tenant is skipped entirely;
re-processing without a pre-existing filing still cannot duplicate chunks.
"""

from __future__ import annotations

from typing import Any

from ingestion.chunkers.semantic import chunk_document
from ingestion.fetchers.edgar import EdgarClient
from ingestion.parsers import get_parser
from libs.common.config import Settings, get_settings
from libs.common.logging import get_logger
from libs.schemas.events import ChunkEmbedded, FilingIngested
from libs.schemas.models import Company, FilingSummary, FilingType, IngestResult

log = get_logger(__name__)


class IngestionPipeline:
    def __init__(
        self,
        fetcher: EdgarClient,
        embedder: Any,
        vector_store: Any,
        object_store: Any,
        publisher: Any | None = None,
        *,
        settings: Settings | None = None,
        tenant_id: str | None = None,
    ) -> None:
        self.fetcher = fetcher
        self.embedder = embedder
        self.vector_store = vector_store
        self.object_store = object_store
        self.publisher = publisher
        self.settings = settings or get_settings()
        self.tenant_id = tenant_id or self.settings.default_tenant_id

    async def _publish(self, event: Any) -> None:
        if self.publisher is None:
            return
        try:
            await self.publisher.publish(event.envelope())
        except Exception as exc:  # noqa: BLE001 - event emission must not break ingestion
            log.warning("event_publish_failed", event_type=event.event_type.value, error=str(exc))

    async def ingest_ticker(
        self,
        ticker: str,
        *,
        filing_types: list[FilingType] | None = None,
        limit: int = 1,
    ) -> IngestResult:
        company = await self.fetcher.resolve_ticker(ticker)
        return await self.ingest_company(company, filing_types=filing_types, limit=limit)

    async def ingest_cik(
        self,
        cik: str,
        *,
        filing_types: list[FilingType] | None = None,
        limit: int = 1,
    ) -> IngestResult:
        company = await self.fetcher.get_company(cik)
        return await self.ingest_company(company, filing_types=filing_types, limit=limit)

    async def ingest_company(
        self,
        company: Company,
        *,
        filing_types: list[FilingType] | None = None,
        limit: int = 1,
    ) -> IngestResult:
        types = filing_types or [FilingType.TEN_K]
        result = IngestResult(
            ticker=company.ticker,
            cik=company.cik,
            company_name=company.name,
            filings_processed=0,
            chunks_indexed=0,
            duplicates_skipped=0,
        )
        filings = await self.fetcher.list_filings(company.cik, types, limit)
        for filing in filings:
            try:
                chunks = await self.ingest_filing(company, filing)
                if chunks is None:
                    result.duplicates_skipped += 1
                else:
                    result.filings_processed += 1
                    result.chunks_indexed += chunks
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "filing_ingest_failed",
                    accession=filing.accession,
                    cik=filing.cik,
                    error=str(exc),
                )
                result.errors.append(f"{filing.accession}: {exc}")
        return result

    async def ingest_filing(self, company: Company, filing: FilingSummary) -> int | None:
        existing = await self.vector_store.get_filing(self.tenant_id, filing.accession)
        if existing is not None:
            log.info("filing_already_indexed", accession=filing.accession)
            return None

        raw, raw_key = await self.fetcher.fetch_and_cache(filing)
        filename = filing.primary_document or "document.html"
        parser = get_parser(filename)
        doc = parser.parse(raw)
        if not doc.text.strip():
            raise ValueError("parsed document is empty")

        parsed_key = f"parsed/{filing.cik}/{filing.accession}/document.json"
        await self.object_store.put_json(
            parsed_key,
            {
                "text": doc.text,
                "source_type": doc.source_type,
                "sections": [
                    {"name": s.name, "start": s.start, "end": s.end} for s in doc.sections
                ],
            },
        )

        chunks = chunk_document(
            doc,
            tenant_id=self.tenant_id,
            company_cik=company.cik,
            company_name=company.name,
            accession=filing.accession,
            filing_type=filing.filing_type,
            filing_date=filing.filing_date,
            source_url=filing.source_url,
        )
        if not chunks:
            raise ValueError("no chunks produced")

        vectors = await self.embedder.aembed([c.text for c in chunks])
        for chunk, vector in zip(chunks, vectors, strict=False):
            chunk.embedding = vector
        await self.vector_store.upsert(chunks)

        await self._publish(
            FilingIngested(
                tenant_id=self.tenant_id,
                cik=company.cik,
                accession=filing.accession,
                filing_type=filing.filing_type.value,
                filing_date=filing.filing_date,
                content_hash=chunks[0].text_hash,
                raw_s3_key=raw_key,
                parsed_s3_key=parsed_key,
                sections=doc.section_names(),
                chunk_count=len(chunks),
            )
        )
        for chunk in chunks:
            await self._publish(
                ChunkEmbedded(
                    tenant_id=self.tenant_id,
                    chunk_id=chunk.chunk_id,
                    cik=chunk.company_cik,
                    accession=chunk.accession,
                    section=chunk.section,
                    filing_type=chunk.filing_type.value,
                    text_hash=chunk.text_hash,
                    embedding_dim=len(chunk.embedding or []),
                )
            )
        log.info(
            "filing_indexed",
            accession=filing.accession,
            cik=filing.cik,
            chunks=len(chunks),
        )
        return len(chunks)
