from graphbuilder.extractors import (
    ExtractionResult,
    RuleBasedExtractor,
    canonical,
    resolve_entities,
)

TEXT = (
    "Apple Inc. faces significant supply chain risk and litigation risk. "
    "Apple CEO Tim Cook leads the company. Acme Corporation supplies components to Apple Inc. "
    "Apple competes with Samsung Electronics in the smartphone market. "
    "The company operates in China and Europe."
)


def run():
    return RuleBasedExtractor().extract(
        TEXT,
        tenant_id="t",
        company_cik="320193",
        company_name="Apple Inc.",
        chunk_id="c1",
        accession="acc-1",
    )


def test_extracts_typed_entities_with_provenance():
    result = run()
    types = {e.type for e in result.entities}
    assert {"Company", "Person", "Supplier", "Competitor", "RiskFactor", "Region"} <= types
    for entity in result.entities:
        assert entity.provenance[0].chunk_id == "c1"
        assert entity.provenance[0].accession == "acc-1"


def test_company_is_cik_keyed():
    result = run()
    company = [e for e in result.entities if e.type == "Company"][0]
    assert company.key == "Company:320193"
    assert company.properties["cik"] == "320193"


def test_relations_have_valid_endpoints():
    result = run()
    keys = {e.key for e in result.entities}
    assert result.relations
    for relation in result.relations:
        assert relation.source in keys
        assert relation.target in keys
        assert relation.provenance


def test_validation_and_dedupe():
    result = run()
    validated = ExtractionResult.model_validate(result.model_dump())
    assert len(validated.entities) == len(result.entities)
    names = [e.key for e in result.entities]
    assert len(names) == len(set(names))
    assert canonical("Apple, Inc.") == "apple inc"


def test_resolve_merges_duplicate_provenance():
    base = run().entities[0]
    other = base.model_copy(
        update={"provenance": [base.provenance[0].model_copy(update={"chunk_id": "c2"})]}
    )
    merged = resolve_entities([base, other])
    assert len(merged) == 1
    assert {p.chunk_id for p in merged[0].provenance} == {"c1", "c2"}
