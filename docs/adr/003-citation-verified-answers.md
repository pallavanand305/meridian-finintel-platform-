# ADR-003: Citation-verified, evidence-only answers

## Context
Financial answers must be auditable. LLMs can fabricate claims and citations.

## Decision
Prompt the model with numbered, sanitized retrieved chunks and require `[n]` citations.
After generation, parse references, map them to chunks retrieved for this request, and
verify they exist. If no valid citation or the best retrieval score is below threshold,
return `insufficient_evidence=true` with an empty citation list and a disclaimer. All
responses carry a non-advice disclaimer.

## Consequences
- Every grounded answer is traceable to accession/section/offsets.
- Higher refusal rate on weak corpora; this is intended and monitored.
- Citation validation is a hard gate, not a prompt suggestion.

## Alternatives
Free-form answers (unauditable), post-hoc retrieval of claims (weaker, still gated).
