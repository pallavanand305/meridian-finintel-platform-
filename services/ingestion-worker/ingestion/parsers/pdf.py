"""PDF filing parser built on PyPDF2."""

from __future__ import annotations

from io import BytesIO

from ingestion.parsers.document import ParsedDocument, detect_sections, normalize_text


class PdfParser:
    source_type = "pdf"

    def parse(self, raw: bytes) -> ParsedDocument:
        from PyPDF2 import PdfReader

        reader = PdfReader(BytesIO(raw))
        pages = [(page.extract_text() or "") for page in reader.pages]
        text = normalize_text("\n".join(pages))
        return ParsedDocument(text=text, sections=detect_sections(text), source_type="pdf")
