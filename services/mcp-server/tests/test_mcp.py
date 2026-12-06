def test_health(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").status_code == 200


def test_list_tools(client):
    body = client.get("/v1/tools").json()
    names = {tool["name"] for tool in body["tools"]}
    assert {
        "search_filings",
        "get_filing",
        "graph_query",
        "list_companies",
        "ingest_filings",
    } <= names
    assert "disclaimer" in body


def test_rest_tool_call_is_tenant_scoped(client, fake_upstream):
    resp = client.post(
        "/v1/tools/search_filings/call",
        json={"name": "search_filings", "arguments": {"question": "risks?"}},
        headers={"X-Tenant-Id": "tenant-9"},
    )
    assert resp.status_code == 200
    assert fake_upstream.calls[-1][1] == "tenant-9"
    assert resp.json()["answer"].startswith("Apple")


def test_rpc_initialize_and_list(client):
    init = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init.json()["result"]["serverInfo"]["name"] == "meridian-finintel"
    tools = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tools.json()["result"]["tools"]


def test_rpc_tool_call_returns_text_content(client, fake_upstream):
    resp = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "search_filings", "arguments": {"question": "risk"}},
        },
    )
    body = resp.json()
    assert body["result"]["isError"] is False
    assert body["result"]["content"][0]["type"] == "text"


def test_rpc_unknown_tool_and_method(client):
    unknown = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nope"}},
    )
    assert unknown.json()["error"]["code"] == -32602
    method = client.post("/mcp", json={"jsonrpc": "2.0", "id": 5, "method": "nope"})
    assert method.json()["error"]["code"] == -32601
