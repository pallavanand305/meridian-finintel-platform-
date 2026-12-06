# Retrieval and evaluation

## Retrieval pipeline

`queryservice.core.retrieval.RetrievalPipeline` composes:

1. **Rewrite**: normalizes the question and derives intent entity types from keywords
   (e.g. "executive/CEO" -> Person, "supplier" -> Supplier, "risk" -> RiskFactor).
2. **Subqueries**: original question plus intent-targeted variants improve recall for
   multi-hop and relational questions.
3. **Hybrid search**: dense vectors plus a lexical signal over chunk text; scores are
   fused with Reciprocal Rank Fusion (RRF), which is robust to score-scale mismatch.
4. **Graph anchoring**: for detected intents, look up the company in the graph, collect
   related entities/relations, and fetch their provenance chunks. Graph-derived
   candidates receive reserved slots so they are not crowded out by dense hits.
5. **Rerank**: combine fused rank, section priors (Risk Factors, MD&A), recency, and
   graph support; deduplicate by chunk ID.
6. **Threshold**: if the best final score is below `min_retrieval_score`, return no
   evidence so the answer layer refuses rather than hallucinating.

Multiple companies can be filtered explicitly (`filters.company_ciks`), and every
storage call is tenant-scoped.

## Citation enforcement

`core/citation.py` parses `[n]` references, maps them to the numbered context, and
verifies the cited chunk was actually retrieved for this request. The final
`AnswerWithCitations` includes accession, section, char offsets, quote, and score.
If validation fails, or the model returns no usable citations, the response becomes
`insufficient_evidence=true` with an empty citation list and the standard disclaimer.

## Evaluation harness

### Retrieval (multi-hop) — `ml/evaluation/retrieval_eval.py`

Builds a small corpus where the answer-bearing chunk is reachable only via a graph
relation (supplier/competitor). It compares vector-only retrieval against graph-
expanded retrieval using the real pipeline and graph store.

| Metric | Vector only | Graph expanded |
| --- | --- | --- |
| Recall@1 | 0.00 | 1.00 |
| MRR | 0.00 | 1.00 |
| Cases | 2 | 2 |

The absolute case count is intentionally small; the value is that the harness drives
the real retrieval code and demonstrates the mechanism.

### Grounding — `ml/evaluation/grounding_eval.py`

Runs answer generation over the dataset and measures citation precision (citations
that map to retrieved evidence) and answer rate (grounded answers / cases). Result:
citation precision 1.00, answer rate 1.00, with refusal on unsupported questions.

### Prompt injection — `ml/evaluation/injection_eval.py`

Detects instruction-override, exfiltration, role-play and delimiter-smuggling attempts
on ingress and in retrieved context. Result: detection 1.00, false positives 0.00 on
the curated set.

### Classification — `ml/evaluation/classification.py`

Held-out macro-F1 for the risk-sentiment model. Result: 1.00 on the synthetic dataset.

## Promotion gates

`ml/registry/registry.py` enforces:

| Gate | Threshold |
| --- | --- |
| macro_f1 | >= 0.75 |
| citation_precision | >= 0.90 |
| injection_detection | >= 0.90 |
| eval_cases | >= 20 |

A model may move `staging -> production` only if all gates pass; `FileModelRegistry`
(and the MLflow tracker) record versions and allow rollback to the previous production
version. Training report: macro_f1 1.00, citation_precision 1.00, injection_detection
1.00, eval_cases 45 — all gates passed.

## Monitoring

- Drift: Population Stability Index (PSI) over recent vs reference prediction/text
  distributions (`ml/monitoring/drift.py`).
- Calibration: Expected Calibration Error (ECE) for confidence scores.
- Online proxies: insufficient-evidence rate, citation rate, latency, error rate,
  feedback rating. A sustained shift opens a retraining review.

## Reproduce

```bash
python -m pytest services/graph-builder/tests/test_retrieval_eval.py
python -m ml.evaluation.retrieval_eval
python -m ml.training.train --report artifacts/evaluation/report.json
```

## Limitations

Synthetic corpora prove wiring and gates, not real-world quality. Before production,
replace with labeled analyst questions, human citation audits, and statistically
meaningful sample sizes; track per-tenant slices to avoid aggregate masking.
