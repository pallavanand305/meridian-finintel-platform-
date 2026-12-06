"""SEC EDGAR client for real public filings.

Rules enforced here:
* descriptive ``User-Agent`` containing a configured contact email;
* rate limiting below the SEC's 10 requests/second guideline;
* raw documents cached to object storage (S3/MinIO) before parsing.
"""

from __future__ import annotations

from datetime import date

import httpx

from libs.common.config import Settings, get_settings
from libs.common.logging import get_logger
from libs.common.retry import AsyncRateLimiter, retry_async
from libs.schemas.models import Company, FilingSummary, FilingType

log = get_logger(__name__)

_TICKER_URL = "https://www.sec.gov/files/company_tickers.json"
_ALLOWED_FORMS = {"10-K", "10-Q", "8-K", "20-F", "40-F", "6-K"}


class EdgarError(Exception):
    pass


class EdgarClient:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: httpx.AsyncClient | None = None,
        object_store=None,
    ) -> None:
        self.settings = settings or get_settings()
        self._limiter = AsyncRateLimiter(self.settings.edgar_max_rps)
        self._client = client
        self._owns_client = client is None
        self.object_store = object_store

    # ------------------------------------------------------------------ http
    def _new_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            headers=self.headers,
            follow_redirects=True,
        )

    @property
    def headers(self) -> dict[str, str]:
        ua = self.settings.edgar_user_agent.strip()
        if "@" not in ua:
            ua = f"{ua} {self.settings.edgar_contact_email}".strip()
        return {"User-Agent": ua, "Accept-Encoding": "gzip, deflate", "Accept": "*/*"}

    async def _get(self, url: str) -> httpx.Response:
        client = self._client or self._new_client()

        async def _do() -> httpx.Response:
            await self._limiter.acquire()
            resp = await client.get(url, headers=self.headers)
            if resp.status_code >= 500:
                raise ConnectionError(f"EDGAR {resp.status_code} for {url}")
            resp.raise_for_status()
            return resp

        try:
            return await retry_async(_do, attempts=3)
        finally:
            if self._client is None:
                await client.aclose()

    async def close(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()

    # -------------------------------------------------------------- resolve
    async def resolve_ticker(self, ticker: str) -> Company:
        ticker = ticker.strip().upper()
        resp = await self._get(_TICKER_URL)
        data = resp.json()
        for entry in data.values():
            if str(entry.get("ticker", "")).upper() == ticker:
                return Company(
                    cik=str(entry["cik_str"]).zfill(10),
                    ticker=ticker,
                    name=entry.get("title", ticker),
                )
        raise EdgarError(f"ticker not found in EDGAR company_tickers: {ticker}")

    async def get_company(self, cik: str) -> Company:
        cik10 = str(cik).zfill(10)
        resp = await self._get(f"{self.settings.edgar_base_url}/submissions/CIK{cik10}.json")
        data = resp.json()
        tickers = data.get("tickers") or []
        return Company(
            cik=cik10,
            ticker=tickers[0] if tickers else None,
            name=data.get("name", cik10),
            sic=data.get("sic"),
            fye=data.get("fiscalYearEnd"),
        )

    # --------------------------------------------------------------- filings
    async def list_filings(
        self,
        cik: str,
        filing_types: list[FilingType] | None = None,
        limit: int = 5,
    ) -> list[FilingSummary]:
        cik10 = str(cik).zfill(10)
        resp = await self._get(f"{self.settings.edgar_base_url}/submissions/CIK{cik10}.json")
        data = resp.json()
        wanted = {ft.value for ft in (filing_types or [FilingType.TEN_K])}
        recent = data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accessions = recent.get("accessionNumber", [])
        filing_dates = recent.get("filingDate", [])
        report_dates = recent.get("reportDate", [])
        primary_docs = recent.get("primaryDocument", [])

        filings: list[FilingSummary] = []
        for i, form in enumerate(forms):
            if form not in wanted and not (form in _ALLOWED_FORMS and "other" in wanted):
                continue
            accession = accessions[i]
            primary = primary_docs[i] if i < len(primary_docs) else ""
            fdate = _parse_date(filing_dates[i]) if i < len(filing_dates) else date.today()
            rdate = (
                _parse_date(report_dates[i]) if i < len(report_dates) and report_dates[i] else None
            )
            ftype = _coerce_type(form)
            filings.append(
                FilingSummary(
                    accession=accession,
                    cik=cik10,
                    company_name=data.get("name"),
                    filing_type=ftype,
                    filing_date=fdate,
                    period_of_report=rdate,
                    primary_document=primary,
                    source_url=self.document_url(cik10, accession, primary),
                )
            )
            if len(filings) >= limit:
                break
        if not filings:
            raise EdgarError(f"no filings matching {sorted(wanted)} for CIK {cik10}")
        return filings

    def document_url(self, cik: str, accession: str, primary_document: str) -> str:
        cik_int = str(int(cik))
        accession_nodash = accession.replace("-", "")
        return (
            f"{self.settings.edgar_archives_url}/Archives/edgar/data/"
            f"{cik_int}/{accession_nodash}/{primary_document}"
        )

    # --------------------------------------------------------------- download
    async def download_document(self, filing: FilingSummary) -> bytes:
        if not filing.source_url:
            raise EdgarError(f"filing {filing.accession} has no source URL")
        resp = await self._get(filing.source_url)
        return resp.content

    async def fetch_and_cache(self, filing: FilingSummary) -> tuple[bytes, str]:
        raw = await self.download_document(filing)
        filename = filing.primary_document or "document.html"
        key = f"raw/{filing.cik}/{filing.accession}/{filename}"
        if self.object_store is not None:
            if not await self.object_store.exists(key):
                content_type = (
                    "text/html"
                    if filename.lower().endswith((".htm", ".html"))
                    else "application/octet-stream"
                )
                await self.object_store.put_bytes(key, raw, content_type)
                log.info("raw_cached", key=key, bytes=len(raw))
        return raw, key


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return date.today()


def _coerce_type(form: str) -> FilingType:
    for ft in (FilingType.TEN_K, FilingType.TEN_Q, FilingType.EIGHT_K):
        if form == ft.value:
            return ft
    return FilingType.OTHER
