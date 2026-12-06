# Runbook: model promotion and rollback

## Promotion
1. Train: `python -m ml.training.train --report artifacts/evaluation/report.json`.
2. Gates must pass: macro-F1 >= 0.75, citation precision >= 0.90, injection detection
   >= 0.90, eval cases >= 20.
3. Register as `staging` (`FileModelRegistry`/MLflow), run real-provider evals and a
   canary, then promote to `production`. CI (`ml-gates.yml`) blocks failures.

## Symptoms of a bad model
- Insufficient-evidence rate spikes or citation precision drops.
- Feedback ratings fall; injection alerts rise.
- Latency/cost regression from a larger model.

## Rollback
1. Identify the last good `production` version in the registry/MLflow.
2. Re-promote it:
   `python -c "from ml.registry.registry import FileModelRegistry; FileModelRegistry('artifacts/registry').promote('<version>')"`
   (or use the registry API/marker).
3. If retrieval embeddings changed, switch the collection alias back and invalidate the
   query cache.
4. Verify with the golden query set and the evaluation harness; confirm metrics recover.

## Post-incident
- Archive the bad version, record the failing metric/slice, add a regression case to the
  evaluation dataset, and tighten or add a gate if the failure was catchable offline.
