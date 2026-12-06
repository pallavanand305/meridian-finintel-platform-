# Meridian ML Inference

Embedding (and tagging) inference service used by ingestion/query.

## Run
```bash
uvicorn mlinference.main:app --host 0.0.0.0 --port 8003
```

## Endpoints
- `POST /v1/embed` - batch embeddings
- `POST /v1/tag` - risk/sentiment labels (when model available)
- `GET /healthz`, `GET /readyz`

## Config
`MODEL_NAME`, `MODEL_STAGE`, `MLFLOW_TRACKING_URI`, device/batching settings. Defaults to deterministic/local-safe behavior for tests.

## Tests
```bash
python -m pytest services/ml-inference/tests -q
```
