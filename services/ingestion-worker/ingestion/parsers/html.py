"""HTML filing parser built on lxml."""

from __future__ import annotations

from lxml import html as lxml_html

from ingestion.parsers.document import ParsedDocument, detect_sections, normalize_text

_DROP_TAGS = {"script", "style", "noscript", "head", "meta", "link"}


class HtmlParser:
    source_type = "html"

    def parse(self, raw: bytes) -> ParsedDocument:
        if isinstance(raw, str):
            raw = raw.encode("utf-8", errors="ignore")
        try:
            tree = lxml_html.fromstring(raw)
        except Exception:
            text = normalize_text(raw.decode("utf-8", errors="ignore"))
            return ParsedDocument(text=text, sections=detect_sections(text), source_type="html")

        for el in list(tree.iter()):
            if not isinstance(el.tag, str):
                continue
            if el.tag.lower() in _DROP_TAGS:
                el.drop_tree()

        lines = [t.strip() for t in tree.itertext() if t and t.strip()]
        text = normalize_text("\n".join(lines))
        return ParsedDocument(text=text, sections=detect_sections(text), source_type="html")
