# ADR-008: Model promotion gates and registry

## Context
Model updates can silently regress quality or safety.

## Decision
Train/evaluate offline, then require gates before `staging -> production`: macro-F1
>= 0.75, citation precision >= 0.90, injection detection >= 0.90, eval cases >= 20.
Record versions and metrics in a file registry (and optional MLflow), support rollback
to the previous production version. CI runs the gates on model changes.

## Consequences
- Objective promotion criteria and an audit trail.
- Gate thresholds need periodic review as datasets mature.
- Small datasets can be gamed; expand and slice evaluations over time.

## Alternatives
Manual promotion (inconsistent), canary-only (still needs offline signal).
