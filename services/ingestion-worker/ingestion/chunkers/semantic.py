"""Section-aware, sentence-boundary chunking with overlap.

Chunks never cross a detected section boundary, which keeps citations attached
to the right Item and improves retrieval precision. Character offsets are
absolute within the parsed document so a citation can be verified against the
original text.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

from ingestion.parsers.document import ParsedDocument
from libs.common.ids import content_hash, deterministic_uuid
from libs.schemas.models import Chunk, FilingType


def window_bounds(text: str, max_chars: int, overlap: int) -> Iterator[tuple[int, int]]:
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap < 0 or overlap >= max_chars:
        raise ValueError("overlap must satisfy 0 <= overlap < max_chars")
    n = len(text)
    start = 0
    while start < n:
        end = min(start + max_chars, n)
        if end < n:
            window = text[start:end]
            min_break = int(max_chars * 0.6)
            candidates = [window.rfind("\n"), window.rfind(". "), window.rfind("; ")]
            best = max(candidates)
            if best >= min_break:
                end = start + best + 1
        yield start, end
        if end >= n:
            break
        start = max(end - overlap, start + 1)


def _trimmed(text: str, start: int, end: int) -> tuple[int, int, str]:
    raw = text[start:end]
    left = len(raw) - len(raw.lstrip())
    right = len(raw) - len(raw.rstrip())
    cs = start + left
    ce = end - right
    return cs, ce, text[cs:ce]


def chunk_document(
    doc: ParsedDocument,
    *,
    tenant_id: str,
    company_cik: str,
    company_name: str | None,
    accession: str,
    filing_type: FilingType,
    filing_date: date,
    source_url: str | None = None,
    max_chars: int = 1200,
    overlap: int = 150,
) -> list[Chunk]:
    if not tenant_id:
        raise ValueError("tenant_id is required")
    chunks: list[Chunk] = []
    index = 0
    sections = doc.sections or []
    if not sections:
        return chunks
    for section in sections:
        section_text = section.text
        if not section_text.strip():
            continue
        for local_start, local_end in window_bounds(section_text, max_chars, overlap):
            cs, ce, chunk_text = _trimmed(section_text, local_start, local_end)
            if not chunk_text:
                continue
            abs_start = section.start + cs
            abs_end = section.start + ce
            text_hash = content_hash(chunk_text)
            chunk_id = deterministic_uuid(
                "chunk", tenant_id, accession, section.name, str(index), text_hash
            )
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    tenant_id=tenant_id,
                    company_cik=company_cik,
                    company_name=company_name,
                    accession=accession,
                    filing_type=filing_type,
                    filing_date=filing_date,
                    section=section.name,
                    text=chunk_text,
                    char_start=abs_start,
                    char_end=abs_end,
                    text_hash=text_hash,
                    chunk_index=index,
                    source_url=source_url,
                )
            )
            index += 1
    return chunks
