from datetime import date

import pytest
from ingestion.chunkers.semantic import chunk_document, window_bounds
from ingestion.parsers.document import detect_sections, normalize_text
from ingestion.parsers.html import HtmlParser

from libs.schemas.models import FilingType

FIXTURE_HTML = """
<html><head><style>.x{color:red}</style></head><body>
<p>UNITED STATES SECURITIES AND EXCHANGE COMMISSION</p>
<h1>Item 1. Business</h1>
<p>Apple designs and sells consumer electronics and services worldwide.</p>
<h1>Item 1A. Risk Factors</h1>
<p>The Company's business is subject to supply chain risk and macroeconomic conditions.
Global demand for the Company's products may decline and harm results.</p>
<h1>Item 7. Management's Discussion and Analysis of Financial Condition</h1>
<p>Net sales increased in the fiscal year due to services growth. Gross margin expanded.</p>
<h1>Item 8. Financial Statements and Supplementary Data</h1>
<p>See the consolidated financial statements included herein.</p>
</body></html>
"""


def test_normalize_text_collapses_whitespace():
    assert normalize_text("a\t\tb\r\n\r\n  c  ") == "a b\nc"


def test_html_parser_detects_sections():
    doc = HtmlParser().parse(FIXTURE_HTML.encode())
    names = doc.section_names()
    assert "Item 1A Risk Factors" in names
    assert "Item 7 MD&A" in names
    assert "Item 8 Financial Statements" in names
    risk = next(s for s in doc.sections if s.name == "Item 1A Risk Factors")
    assert "supply chain risk" in risk.text
    assert ".x{color:red}" not in doc.text


def test_section_offsets_are_consistent():
    doc = HtmlParser().parse(FIXTURE_HTML.encode())
    for section in doc.sections:
        assert doc.text[section.start : section.end] == section.text


def test_detect_sections_no_headers():
    sections = detect_sections("just some text without items")
    assert sections[0].name == "Full Document"


def test_window_bounds_overlap_and_progress():
    text = "sentence one. " * 200
    windows = list(window_bounds(text, max_chars=200, overlap=40))
    assert windows
    for start, end in windows:
        assert end > start
        assert end - start <= 200
    # consecutive windows overlap
    assert windows[1][0] < windows[0][1]


def test_chunking_is_deterministic_and_section_aware():
    doc = HtmlParser().parse(FIXTURE_HTML.encode())
    kwargs = {
        "tenant_id": "t1",
        "company_cik": "0000320193",
        "company_name": "Apple Inc.",
        "accession": "0000320193-24-000123",
        "filing_type": FilingType.TEN_K,
        "filing_date": date(2024, 11, 1),
        "max_chars": 120,
        "overlap": 20,
    }
    chunks_a = chunk_document(doc, **kwargs)
    chunks_b = chunk_document(doc, **kwargs)
    assert [c.chunk_id for c in chunks_a] == [c.chunk_id for c in chunks_b]
    assert chunks_a and all(c.tenant_id == "t1" for c in chunks_a)
    for chunk in chunks_a:
        assert doc.text[chunk.char_start : chunk.char_end] == chunk.text
        assert chunk.section != "unknown"


def test_chunking_rejects_bad_overlap():
    doc = HtmlParser().parse(FIXTURE_HTML.encode())
    with pytest.raises(ValueError):
        chunk_document(
            doc,
            tenant_id="t",
            company_cik="1",
            company_name=None,
            accession="a",
            filing_type=FilingType.TEN_K,
            filing_date=date.today(),
            max_chars=100,
            overlap=100,
        )
