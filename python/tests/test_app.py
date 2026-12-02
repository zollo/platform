from __future__ import annotations

import json
import logging

from tests.sample_app import app, mcp

MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _rpc(client, headers, method, params=None, url="/mcp"):
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    resp = client.post(url, headers={**MCP_HEADERS, **headers}, content=json.dumps(body))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _key(client) -> dict[str, str]:
    key = client.post("/api/keys", headers=client.alice).json()["key"]
    return {"Authorization": f"Bearer {key}"}


# ----------------------------------------------------------------- auth + errors


def test_auth_dependencies(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.get("/api/me", headers=client.alice).json() == {"email": "alice@example.com"}
    key = _key(client)
    assert client.get("/api/me", headers=key).status_code == 200
    # Keys can't do session-only things.
    assert client.post("/api/keys", headers=key).status_code == 403
    assert client.get("/api/admin/stats", headers=client.alice).status_code == 403
    assert client.get("/api/admin/stats", headers=client.admin).status_code == 200


def test_domain_errors_map_to_http(client):
    resp = client.get("/api/boom")
    assert resp.status_code == 400 and resp.json() == {"detail": "nope"}
    resp = client.get("/api/notes/2", headers=client.alice)
    assert resp.status_code == 404 and resp.json() == {"detail": "Note not found"}


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "env": "test"}
    assert client.get("/api/health/ready").json() == {"database": True}


# ----------------------------------------------------------------- observability


def test_request_id_and_metrics(client):
    resp = client.get("/api/notes/1", headers={**client.alice, "X-Request-ID": "abc-123"})
    assert resp.headers["x-request-id"] == "abc-123"
    generated = client.get("/api/health").headers["x-request-id"]
    assert len(generated) == 32
    # A hostile id is replaced, not echoed.
    assert client.get("/api/health", headers={"X-Request-ID": "a b\nc"}).headers["x-request-id"] != "a b\nc"
    client.get("/api/deep/items/7", headers=client.alice)
    metrics = client.get("/metrics").text
    assert 'route="/api/notes/{note_id}"' in metrics
    assert 'route="/api/deep/items/{item_id}"' in metrics
    assert (
        'http_requests_total{method="GET",route="/api/notes/{note_id}",service="sample",status="200"}'
        in metrics
    )
    assert "/api/health" not in metrics  # probes are not counted
    assert "/metrics" not in app.openapi()["paths"]


def test_access_log_is_json_with_request_id(client, capfd):
    client.get("/api/notes/1", headers={**client.alice, "X-Request-ID": "log-1"})
    lines = [json.loads(line) for line in capfd.readouterr().out.splitlines() if line.startswith("{")]
    access = [
        line for line in lines if line.get("message") == "request" and line.get("request_id") == "log-1"
    ]
    assert access, lines
    assert access[0]["route"] == "/api/notes/{note_id}" and access[0]["status"] == 200
    assert access[0]["service"] == "sample"
    assert logging.getLogger("uvicorn.access").disabled


# ----------------------------------------------------------------- MCP


def test_tools_generated_from_openapi():
    names = {t.name for t in mcp.tools()}
    assert names == {
        "whoami",
        "create_note",
        "get_note",
        "upload_file",
        "admin_stats",
        "maybe_note",
        "get_text",
        "bug",
        "get_item",
    }
    tools = {t.name: t for t in mcp.tools()}
    note = tools["create_note"]
    assert note.input_schema["required"] == ["title"]
    assert set(note.input_schema["properties"]) == {"title", "body", "tag"}
    assert tools["get_note"].annotations.read_only_hint is True
    upload = tools["upload_file"].input_schema["properties"]["file"]
    assert upload["contentEncoding"] == "base64"
    assert {t.name for t in mcp.tools(admin=False)} == names - {"admin_stats"}


def test_mcp_requires_auth(client):
    resp = client.post("/mcp", headers=MCP_HEADERS, content="{}")
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"
    assert resp.json()["detail"] == "An API key is required."


def test_mcp_calls_run_the_real_routes(client):
    key = _key(client)
    init = _rpc(
        client,
        key,
        "initialize",
        {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
    )
    assert init["result"]["serverInfo"]["name"] == "sample"
    listed = {t["name"] for t in _rpc(client, key, "tools/list", {})["result"]["tools"]}
    assert "admin_stats" not in listed  # alice isn't an admin
    result = _rpc(client, key, "tools/call", {"name": "create_note", "arguments": {"title": "hi"}})["result"]
    assert result["structuredContent"] == {"title": "hi", "body": "", "tag": None}
    # Models often send null for every optional argument: a null for a field that can't
    # be null means "not given"; a nullable field keeps its null.
    nulls = {"title": "hi", "body": None, "tag": None}
    result = _rpc(client, key, "tools/call", {"name": "create_note", "arguments": nulls})["result"]
    assert not result.get("isError") and result["structuredContent"]["body"] == ""
    missing = _rpc(client, key, "tools/call", {"name": "get_note", "arguments": {"note_id": 2}})["result"]
    assert missing["isError"] and missing["content"][0]["text"] == "404 Note not found"
    up = _rpc(
        client, key, "tools/call", {"name": "upload_file", "arguments": {"file": "aGVsbG8=", "label": "x"}}
    )["result"]
    assert up["structuredContent"] == {"size": 5, "label": "x"}
    # Non-object outputs (an optional model) are wrapped in `result`, whatever comes back.
    maybe = _rpc(client, key, "tools/call", {"name": "maybe_note", "arguments": {}})["result"]
    assert maybe["structuredContent"] == {"result": {"title": "latest", "body": "", "tag": None}}
    empty = _rpc(client, key, "tools/call", {"name": "maybe_note", "arguments": {"empty": True}})
    assert empty["result"]["structuredContent"] == {"result": None}
    text = _rpc(client, key, "tools/call", {"name": "get_text", "arguments": {}})["result"]
    assert text["isError"] and "text/plain" in text["content"][0]["text"]
    bug = _rpc(client, key, "tools/call", {"name": "bug", "arguments": {}})["result"]
    assert bug["isError"] and bug["content"][0]["text"].startswith("500")
    # ?key= for URL-only clients.
    token = key["Authorization"].split()[1]
    assert _rpc(client, {}, "tools/list", {}, url=f"/mcp?key={token}")["result"]["tools"]
    # The /mcp endpoint (a plain Starlette route) gets its own metrics label.
    metrics = client.get("/metrics").text
    assert 'route="/mcp"' in metrics


def test_tools_document_and_export(tmp_path):
    from zollo_platform.mcp import tools_document
    from zollo_platform.openapi_export import cli

    doc = tools_document(mcp)
    assert doc["server"] == "sample" and doc["path"] == "/mcp"
    assert list(doc["excluded_operations"]) == sorted(doc["excluded_operations"])
    out, tools = tmp_path / "openapi.json", tmp_path / "mcp-tools.json"
    cli(
        [str(out), "--mcp-tools", str(tools), "--version", "9.9.9"],
        app_target="tests.sample_app:app",
        mcp_target="tests.sample_app:mcp",
    )
    assert json.loads(out.read_text())["info"]["version"] == "9.9.9"
    assert json.loads(tools.read_text()) == json.loads(json.dumps(doc))


def test_public_mcp_needs_no_key():
    """`resolve_user=None`: an API without accounts serves its tools to anyone."""
    from contextlib import asynccontextmanager

    from fastapi import FastAPI, Header
    from fastapi.testclient import TestClient

    from zollo_platform.mcp import OpenAPIMCP, tools_document

    @asynccontextmanager
    async def lifespan(_):
        async with public.lifespan():
            yield

    api = FastAPI(title="Open", lifespan=lifespan)

    @api.get("/api/echo", operation_id="echo")
    def echo(word: str, authorization: str | None = Header(default=None)) -> dict:
        """Say it back."""
        return {"word": word, "authorization": authorization}

    @api.get("/api/admin/stats", operation_id="admin_stats")
    def admin_stats() -> dict:
        """Admin only."""
        return {}

    public = OpenAPIMCP(api, name="open", title="Open", version="1", instructions="", resolve_user=None)
    public.mount()
    doc = tools_document(public)
    assert public.public and doc["auth"] == "none (public)"
    assert [t["name"] for t in doc["tools"]] == ["echo"]  # admin-only tools never listed
    with TestClient(api) as c:
        init = {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "t", "version": "1"},
        }
        assert _rpc(c, {}, "initialize", init)["result"]["serverInfo"]["name"] == "open"
        assert [t["name"] for t in _rpc(c, {}, "tools/list", {})["result"]["tools"]] == ["echo"]
        call = _rpc(c, {}, "tools/call", {"name": "echo", "arguments": {"word": "hi"}})["result"]
        assert call["structuredContent"] == {"word": "hi", "authorization": None}
        # A bearer sent anyway isn't checked, and reaches the route as sent.
        junk = {"Authorization": "Bearer junk"}
        assert [t["name"] for t in _rpc(c, junk, "tools/list", {})["result"]["tools"]] == ["echo"]
        call = _rpc(c, junk, "tools/call", {"name": "echo", "arguments": {"word": "hi"}})["result"]
        assert call["structuredContent"]["authorization"] == "Bearer junk"
