from pathlib import Path

from ingestion.parsers.document import ParsedDocument, Section, detect_sections, normalize_text
from ingestion.parsers.html import HtmlParser
from ingestion.parsers.pdf import PdfParser

__all__ = [
    "ParsedDocument",
    "Section",
    "detect_sections",
    "normalize_text",
    "HtmlParser",
    "PdfParser",
    "get_parser",
]


def get_parser(filename: str):
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        return PdfParser()
    return HtmlParser()
