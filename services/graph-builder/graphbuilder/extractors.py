"""Entity and relation extraction.

Combines deterministic NER-style regexes with a strict, validated JSON schema.
An optional LLM extraction hook shares the same schema (see ``EXTRACTION_SCHEMA``
and docs/architecture/graph-extraction.md). Every entity and relation carries
provenance: the source chunk id and accession that justified it.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["entities", "relations"],
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["key", "type", "name"],
                "properties": {
                    "key": {"type": "string"},
                    "type": {
                        "type": "string",
                        "enum": [
                            "Company",
                            "Person",
                            "RiskFactor",
                            "Product",
                            "Region",
                            "Supplier",
                            "Competitor",
                        ],
                    },
                    "name": {"type": "string"},
                    "properties": {"type": "object"},
                },
            },
        },
        "relations": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["source", "type", "target"],
                "properties": {
                    "source": {"type": "string"},
                    "type": {
                        "type": "string",
                        "enum": ["executive_of", "supplier_of", "competitor_of", "exposed_to"],
                    },
                    "target": {"type": "string"},
                },
            },
        },
    },
}

_CANON = re.compile(r"[^a-z0-9 ]+")
_PERSON = re.compile(
    r"(?:Chief Executive Officer|Chief Financial Officer|Chief Operating Officer|CEO|CFO|COO|President|Chairman|Director)"
    r"[,:]?\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})"
)
_SUPPLIER = re.compile(
    r"([A-Z][A-Za-z0-9&.\-]*(?:\s+[A-Z][A-Za-z0-9&.\-]*){0,3})\s+"
    r"(?:is a supplier to|supplies|provides components to|is a key supplier of)"
)
_COMPETITOR = re.compile(
    r"(?:competes with|competitors (?:include|are)|principal competitors (?:include|are))\s+"
    r"([A-Z][A-Za-z0-9&.\-]*(?:\s+[A-Z][A-Za-z0-9&.\-]*){0,3})"
)
_RISK = re.compile(r"\b(risk|risks|adverse|uncertaint\w*|harm|decline|lawsuit|litigation)\b", re.I)
_REGIONS = [
    "North America",
    "United States",
    "China",
    "Europe",
    "Japan",
    "Asia Pacific",
    "Latin America",
    "Middle East",
]

_STOP_NAME_WORDS = {
    "The",
    "This",
    "That",
    "These",
    "Those",
    "Our",
    "We",
    "It",
    "In",
    "As",
    "At",
    "On",
    "For",
    "With",
}


def canonical(name: str) -> str:
    return _CANON.sub("", name.lower()).strip()


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str
    accession: str
    tenant_id: str


class EntityIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: str
    type: str
    name: str
    properties: dict[str, Any] = Field(default_factory=dict)
    provenance: list[Provenance] = Field(default_factory=list)


class RelationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source: str
    type: str
    target: str
    properties: dict[str, Any] = Field(default_factory=dict)
    provenance: list[Provenance] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    entities: list[EntityIn] = Field(default_factory=list)
    relations: list[RelationIn] = Field(default_factory=list)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def resolve_entities(entities: list[EntityIn]) -> list[EntityIn]:
    merged: dict[str, EntityIn] = {}
    for entity in entities:
        if entity.key not in merged:
            merged[entity.key] = entity
        else:
            existing = merged[entity.key]
            existing.properties.update(entity.properties)
            seen = {(p.chunk_id, p.accession) for p in existing.provenance}
            for prov in entity.provenance:
                if (prov.chunk_id, prov.accession) not in seen:
                    existing.provenance.append(prov)
    return list(merged.values())


class RuleBasedExtractor:
    def __init__(self, *, max_risks: int = 3) -> None:
        self.max_risks = max_risks

    def extract(
        self,
        text: str,
        *,
        tenant_id: str,
        company_cik: str,
        company_name: str,
        chunk_id: str,
        accession: str,
    ) -> ExtractionResult:
        prov = Provenance(chunk_id=chunk_id, accession=accession, tenant_id=tenant_id)
        company_key = f"Company:{company_cik}"
        entities: list[EntityIn] = [
            EntityIn(
                key=company_key,
                type="Company",
                name=company_name,
                properties={"cik": company_cik},
                provenance=[prov],
            )
        ]
        relations: list[RelationIn] = []

        def _person(match: re.Match) -> None:
            name = match.group(1).strip()
            if name.split()[0] in _STOP_NAME_WORDS:
                return
            key = f"Person:{canonical(name)}"
            entities.append(EntityIn(key=key, type="Person", name=name, provenance=[prov]))
            relations.append(
                RelationIn(source=key, type="executive_of", target=company_key, provenance=[prov])
            )

        for match in _PERSON.finditer(text):
            _person(match)

        for match in _SUPPLIER.finditer(text):
            name = match.group(1).strip()
            if canonical(name) == canonical(company_name) or not name:
                continue
            key = f"Supplier:{canonical(name)}"
            entities.append(EntityIn(key=key, type="Supplier", name=name, provenance=[prov]))
            relations.append(
                RelationIn(source=key, type="supplier_of", target=company_key, provenance=[prov])
            )

        for match in _COMPETITOR.finditer(text):
            name = match.group(1).strip()
            if canonical(name) == canonical(company_name) or not name:
                continue
            key = f"Competitor:{canonical(name)}"
            entities.append(EntityIn(key=key, type="Competitor", name=name, provenance=[prov]))
            relations.append(
                RelationIn(source=company_key, type="competitor_of", target=key, provenance=[prov])
            )

        risks = 0
        for sentence in _sentences(text):
            if risks >= self.max_risks or not _RISK.search(sentence):
                continue
            snippet = sentence[:160]
            key = f"RiskFactor:{canonical(snippet)[:120]}"
            if any(e.key == key for e in entities):
                continue
            entities.append(EntityIn(key=key, type="RiskFactor", name=snippet, provenance=[prov]))
            relations.append(
                RelationIn(source=company_key, type="exposed_to", target=key, provenance=[prov])
            )
            risks += 1

        for region in _REGIONS:
            if region.lower() in text.lower():
                key = f"Region:{canonical(region)}"
                entities.append(EntityIn(key=key, type="Region", name=region, provenance=[prov]))
                relations.append(
                    RelationIn(source=company_key, type="exposed_to", target=key, provenance=[prov])
                )

        return ExtractionResult(
            entities=resolve_entities(entities),
            relations=relations,
        )
