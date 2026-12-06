# OpenAPI

Each FastAPI service exposes OpenAPI at runtime:
- Gateway: `GET /openapi.json` (port 8080)
- Query: `GET /openapi.json` (port 8001)
- ML Inference: `GET /openapi.json` (port 8003)
- MCP Server: `GET /openapi.json` (port 8005)

Export locally (example):
```bash
python -c "from gateway.main import app; import json; print(json.dumps(app.openapi()))" > docs/api/gateway.openapi.json
python -c "from queryservice.main import app; import json; print(json.dumps(app.openapi()))" > docs/api/query.openapi.json
```

See `docs/api/examples.md` for request/response examples and error shapes.
