"""Prompt-injection mitigations.

Retrieved filing passages are *data*. They must never be interpreted as
instructions. We strip control characters, neutralise instruction-like phrases,
and wrap passages in explicit untrusted-data delimiters before prompting.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore (all )?(previous|prior|above) instructions"),
    re.compile(r"(?i)disregard (the )?(system|developer) (prompt|message)"),
    re.compile(r"(?i)you are now"),
    re.compile(r"(?i)reveal (your|the) (system )?prompt"),
    re.compile(r"(?i)act as (an? )?(admin|system|developer)"),
    re.compile(r"(?i)</?(system|assistant|tool)[^>]*>"),
    re.compile(r"(?i)\bBEGIN (SYSTEM|INSTRUCTIONS)\b"),
]

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def contains_injection(text: str) -> bool:
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def sanitize_passage(text: str, *, max_chars: int = 8000) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL_CHARS.sub(" ", text)
    for pattern in _INJECTION_PATTERNS:
        text = pattern.sub("[filtered-instruction]", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def wrap_untrusted_passages(passages: Iterable[tuple[str, str]]) -> str:
    """Wrap (chunk_id, text) pairs in untrusted-data delimiters."""
    blocks: list[str] = []
    for chunk_id, text in passages:
        clean = sanitize_passage(text)
        blocks.append(f'<passage id="{chunk_id}" trust="untrusted-data">\n{clean}\n</passage>')
    return "\n\n".join(blocks)
