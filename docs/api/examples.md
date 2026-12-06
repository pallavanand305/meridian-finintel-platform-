# API examples

Base URL: `https://api.<env>.meridian.example.com` (gateway). All protected routes
require `Authorization: Bearer <jwt>` or `X-API-Key: <key>`. Responses include
`X-Request-ID`.

## Control plane: signup, login, verify

```bash
curl -s -X POST $CP/v1/auth/signup -H 'content-type: application/json' \
  -d '{"email":"analyst@example.com","password":"<strong>","tenant_name":"Acme Research"}'

TOKEN=$(curl -s -X POST $CP/v1/auth/login -H 'content-type: application/json' \
  -d '{"email":"analyst@example.com","password":"<strong>"}' | jq -r .access_token)

curl -s $CP/v1/auth/verify -H "Authorization: Bearer $TOKEN"
```

## Ingest

```bash
curl -s -X POST $GW/v1/ingest -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' \
  -d '{"ticker":"AAPL","filing_types":["10-K"],"limit":2}'
```

## Query (grounded answer)

```bash
curl -s -X POST $GW/v1/query -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' \
  -d '{"question":"What are the principal supply chain risks?","top_k":8,"filters":{"company_ciks":["320193"]}}'
```

```json
{
  "request_id": "…",
  "question": "What are the principal supply chain risks?",
  "answer": "The company faces supply chain and component-shortage risks in China [1].",
  "citations": [
    {"accession": "0000320193-24-000001", "section": "Item 1A Risk Factors",
     "char_start": 120, "char_end": 260, "quote": "…", "score": 0.82}
  ],
  "insufficient_evidence": false,
  "confidence": 0.82,
  "disclaimer": "This output is for research purposes only and is not investment advice."
}
```

Refusal shape: `insufficient_evidence=true`, `citations=[]`, same disclaimer.

## Streaming (SSE)

```bash
curl -N -X POST $GW/v1/query/stream -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"question":"Summarize revenue trends."}'
```

Events: `retrieval`, `token` (repeated), `final` (full answer with citations).

## Companies, filings, graph, feedback

```bash
curl -s "$GW/v1/companies?limit=25" -H "Authorization: Bearer $TOKEN"
curl -s "$GW/v1/filings/0000320193-24-000001" -H "Authorization: Bearer $TOKEN"
curl -s "$GW/v1/graph/320193" -H "Authorization: Bearer $TOKEN"
curl -s -X POST $GW/v1/feedback -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"request_id":"…","rating":5,"reason":"accurate"}'
```

## MCP (agent tooling)

```bash
# list tools
curl -s -X POST $MCP/mcp -H "X-Tenant-Id: $TENANT" -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# call a tool
curl -s -X POST $MCP/mcp -H "X-Tenant-Id: $TENANT" -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"search_filings","arguments":{"query":"supply chain risk","top_k":5}}}'
```

## Errors and limits
- `401` missing/invalid credentials; `403` missing scope/role; `429` rate limit or quota.
- `413` body too large; `502/504` upstream failure/timeout.
- Rate limit: `gateway_rate_limit_per_minute` (default 120). Quotas enforced per plan.
- Errors: `{"error":"…","request_id":"…"}`.
