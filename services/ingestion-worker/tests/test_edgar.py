import httpx
import pytest
from ingestion.fetchers.edgar import EdgarClient, EdgarError

from libs.common.config import Settings
from libs.schemas.models import FilingType

TICKERS = {
    "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    "1": {"cik_str": 789019, "ticker": "MSFT", "title": "Microsoft Corp"},
}

SUBMISSIONS = {
    "cik": "0000320193",
    "name": "Apple Inc.",
    "tickers": ["AAPL"],
    "sic": "3571",
    "fiscalYearEnd": "0928",
    "filings": {
        "recent": {
            "form": ["10-K", "10-Q", "8-K"],
            "accessionNumber": [
                "0000320193-24-000123",
                "0000320193-24-000045",
                "0000320193-24-000010",
            ],
            "filingDate": ["2024-11-01", "2024-08-02", "2024-07-15"],
            "reportDate": ["2024-09-28", "2024-06-29", ""],
            "primaryDocument": ["aapl-20240928.htm", "aapl-20240629.htm", "aapl-8k.htm"],
        }
    },
}


def make_client(settings: Settings, captured: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        path = request.url.path
        if path.endswith("company_tickers.json"):
            return httpx.Response(200, json=TICKERS)
        if "/submissions/" in path:
            return httpx.Response(200, json=SUBMISSIONS)
        if path.startswith("/Archives/"):
            return httpx.Response(200, content=b"<html><body>filing</body></html>")
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async_client = httpx.AsyncClient(transport=transport)
    return EdgarClient(settings, client=async_client)


@pytest.fixture
def settings():
    return Settings(edgar_max_rps=1000, edgar_user_agent="Meridian Bot analyst@meridian.test")


async def test_resolve_ticker_and_user_agent(settings):
    captured: list[httpx.Request] = []
    client = make_client(settings, captured)
    company = await client.resolve_ticker("aapl")
    assert company.cik == "0000320193"
    assert company.name == "Apple Inc."
    ua = captured[0].headers["user-agent"]
    assert "analyst@meridian.test" in ua


async def test_resolve_unknown_ticker(settings):
    client = make_client(settings, [])
    with pytest.raises(EdgarError):
        await client.resolve_ticker("NOPE")


async def test_list_filings_and_download(settings):
    captured: list[httpx.Request] = []
    client = make_client(settings, captured)
    filings = await client.list_filings("0000320193", [FilingType.TEN_K, FilingType.TEN_Q], limit=2)
    assert [f.filing_type for f in filings] == [FilingType.TEN_K, FilingType.TEN_Q]
    assert filings[0].source_url.endswith(
        "/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm"
    )
    raw = await client.download_document(filings[0])
    assert raw.startswith(b"<html>")


async def test_rate_limit_below_sec_cap(settings):
    s = Settings(edgar_max_rps=8)
    client = EdgarClient(s)
    assert client._limiter.max_rps == 8
    assert client._limiter._min_interval == pytest.approx(0.125)
