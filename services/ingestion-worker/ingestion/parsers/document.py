"""Document model, text normalization and section detection.

Sections are detected from real filing headings (Item 1A Risk Factors, Item 7
MD&A, Item 8 Financial Statements, ...) and preserved as chunk metadata so
retrieval and citations can point at the right part of the filing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Section:
    name: str
    start: int
    end: int
    text: str


@dataclass
class ParsedDocument:
    text: str
    sections: list[Section] = field(default_factory=list)
    source_type: str = "html"

    def section_names(self) -> list[str]:
        return [s.name for s in self.sections]


# Ordered so more specific labels win when several could match.
SECTION_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"item\s+1a[\s.:\-\u2013]*risk\s+factors", re.I), "Item 1A Risk Factors"),
    (re.compile(r"item\s+1b[\s.:\-\u2013]*unresolved", re.I), "Item 1B Unresolved Staff Comments"),
    (re.compile(r"item\s+1[\s.:\-\u2013]*business\b", re.I), "Item 1 Business"),
    (re.compile(r"item\s+2[\s.:\-\u2013]*properties", re.I), "Item 2 Properties"),
    (re.compile(r"item\s+3[\s.:\-\u2013]*legal\s+proceedings", re.I), "Item 3 Legal Proceedings"),
    (re.compile(r"item\s+4[\s.:\-\u2013]*mine\s+safety", re.I), "Item 4 Mine Safety"),
    (
        re.compile(r"item\s+7a[\s.:\-\u2013]*quantitative", re.I),
        "Item 7A Quantitative and Qualitative Disclosures",
    ),
    (re.compile(r"item\s+7[\s.:\-\u2013]*management", re.I), "Item 7 MD&A"),
    (
        re.compile(r"item\s+8[\s.:\-\u2013]*financial\s+statements", re.I),
        "Item 8 Financial Statements",
    ),
    (re.compile(r"item\s+9a[\s.:\-\u2013]*controls", re.I), "Item 9A Controls and Procedures"),
    (re.compile(r"item\s+9[\s.:\-\u2013]*other\s+information", re.I), "Item 9 Other Information"),
]


def normalize_text(raw: str) -> str:
    raw = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    lines: list[str] = []
    for line in raw.split("\n"):
        line = re.sub(r"[ \t\f\v]+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def detect_sections(text: str) -> list[Section]:
    hits: dict[int, str] = {}
    for pattern, name in SECTION_PATTERNS:
        for match in pattern.finditer(text):
            hits.setdefault(match.start(), name)
    if not hits:
        return [Section(name="Full Document", start=0, end=len(text), text=text)] if text else []

    ordered = sorted(hits.items())
    sections: list[Section] = []
    if ordered[0][0] > 0:
        pre = text[: ordered[0][0]]
        if pre.strip():
            sections.append(Section(name="Preamble", start=0, end=ordered[0][0], text=pre))
    for idx, (start, name) in enumerate(ordered):
        end = ordered[idx + 1][0] if idx + 1 < len(ordered) else len(text)
        sections.append(Section(name=name, start=start, end=end, text=text[start:end]))
    return sections
