"""Citation verification and evidence-only output guardrails.

An answer is only accepted when every claim cites at least one retrieved chunk
and each cited chunk id maps to a passage we actually retrieved for this tenant
and query. Unverifiable answers are rejected (served as "insufficient evidence").
"""

from __future__ import annotations

import re
from typing import Any

from libs.common.errors import CitationVerificationError
from libs.common.logging import get_logger
from libs.schemas.models import Citation, Claim, RetrievedChunk

log = get_logger(__name__)

_ADVICE_PATTERNS = [
    re.compile(r"(?i)\byou should (buy|sell|hold)\b"),
    re.compile(r"(?i)\bwe (strongly )?recommend (buying|selling|holding)\b"),
    re.compile(r"(?i)\b(buy|sell) this stock\b"),
    re.compile(r"(?i)\bprice target\b"),
]


def enforce_evidence_only(answer: str) -> str:
    cleaned = answer
    for pattern in _ADVICE_PATTERNS:
        cleaned = pattern.sub("[removed-investment-advice]", cleaned)
    return cleaned.strip()


def _validate_claim(raw: Any) -> tuple[str, list[str]]:
    if not isinstance(raw, dict):
        raise CitationVerificationError("claim is not an object")
    text = raw.get("text")
    chunk_ids = raw.get("chunk_ids")
    if not isinstance(text, str) or not text.strip():
        raise CitationVerificationError("claim has no text")
    if not isinstance(chunk_ids, list) or not chunk_ids:
        raise CitationVerificationError(f"claim has no citations: {text[:60]}")
    ids = [str(cid) for cid in chunk_ids if str(cid).strip()]
    if not ids:
        raise CitationVerificationError(f"claim has empty citation ids: {text[:60]}")
    return text.strip(), ids


def build_citations(
    raw_claims: list[dict[str, Any]] | None,
    retrieved: list[RetrievedChunk],
) -> tuple[list[Claim], list[Citation]]:
    if not raw_claims:
        raise CitationVerificationError("no claims returned")
    known = {rc.chunk.chunk_id: rc.chunk for rc in retrieved}
    claims: list[Claim] = []
    flat: list[Citation] = []
    seen: set[str] = set()
    for raw in raw_claims:
        text, chunk_ids = _validate_claim(raw)
        claim_citations: list[Citation] = []
        for chunk_id in chunk_ids:
            chunk = known.get(chunk_id)
            if chunk is None:
                raise CitationVerificationError(
                    f"citation {chunk_id} was not in the retrieved passage set"
                )
            if chunk.char_end <= chunk.char_start or not chunk.text.strip():
                raise CitationVerificationError(f"chunk {chunk_id} has invalid offsets/text")
            citation = Citation(
                chunk_id=chunk.chunk_id,
                accession=chunk.accession,
                company_cik=chunk.company_cik,
                section=chunk.section,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                quote=chunk.text[:280],
            )
            claim_citations.append(citation)
            if chunk_id not in seen:
                seen.add(chunk_id)
                flat.append(citation)
        claims.append(Claim(text=text, citations=claim_citations))
    return claims, flat
